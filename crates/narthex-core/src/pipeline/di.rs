//! The DI graph: structure, caching and cleanup order, owned by the core
//! (task-34 AC#2, doc-31 §2, decision-9).
//!
//! One graph implementation, the same order Python's `Resolver` walks:
//! dependencies resolve depth-first as the handler's slots ask for them,
//! a value is built once per invocation and cached under the dependency
//! it was asked for, `use_cache=False` asks for a fresh one, and every
//! generator provider unwinds in reverse order when the run ends — the
//! failure thrown into each one at its `yield`, so `except` and `finally`
//! around it see the run's own failure.
//!
//! Only the *bodies* cross: `Host::provide` builds the value, and what a
//! provider's own signature asks for comes back through the plan phase,
//! which the graph then resolves through itself — a chain of providers
//! therefore resolves inwards and unwinds outwards exactly as Python's
//! does, because the structure lives here and not in the host.

use std::collections::HashMap;

use serde_json::{Map, Value};

use crate::failures::Failure;
use crate::host::{Cx, Disposer, Function, Host, ParamNeed, Provision, Provisioned};

/// A pending unwind: one generator provider, in the order it was entered.
struct Pending {
    /// How to unwind it. The host created it over its own generator, so
    /// the provider's name (for "yielded more than once") is already its.
    disposer: Disposer,
}

/// The resolver of one invocation: the cache, the unwind stack, and the
/// cycle guard (decision-9's one request scope, lazy, LIFO).
pub struct Resolver<'a, H: Host> {
    host: &'a H,
    cx: Cx<'a>,
    /// Built values, keyed by the dependency asked for — the *original*
    /// one, so an override is what gets called but the cache still answers
    /// under the name the handler wrote.
    cache: HashMap<String, Value>,
    /// Generators to unwind, entered order — popped for LIFO.
    exits: Vec<Pending>,
    /// The providers currently resolving, for a cycle that registration
    /// somehow let through.
    resolving: Vec<String>,
}

impl<'a, H: Host> Resolver<'a, H> {
    /// One resolver for one invocation, on `host`, under `cx`.
    pub fn new(host: &'a H, cx: Cx<'a>) -> Self {
        Self {
            host,
            cx,
            cache: HashMap::new(),
            exits: Vec::new(),
            resolving: Vec::new(),
        }
    }

    /// The value `function` provides: resolved once and cached, or fresh
    /// when `use_cache` is false. The body crosses `provide`; everything
    /// about *when* it is called stays here.
    pub async fn resolve(
        &mut self,
        function: &Function,
        use_cache: bool,
    ) -> Result<Value, Failure> {
        let key = function.key();
        if use_cache && let Some(value) = self.cache.get(&key) {
            return Ok(value.clone());
        }
        if self.resolving.contains(&key) {
            let mut chain = self.resolving.clone();
            chain.push(key);
            return Err(Failure::internal(format!(
                "dependency cycle: {}",
                chain.join(" -> ")
            )));
        }
        self.resolving.push(key.clone());

        // Phase one: what the provider's signature asks for. The plan
        // phase runs no body, so a provider that is about to be built
        // costs a signature read and nothing else.
        let needs = match self
            .host
            .provide(function, Provision::Plan, &self.cx)
            .await?
        {
            Provisioned::Needs(needs) => needs,
            Provisioned::Ready(_) => {
                return Err(Failure::internal(
                    "a provider answered the plan phase with a value",
                ));
            }
        };

        // Resolve the arguments through this same graph, in the order the
        // signature declares them: a chain resolves inwards.
        let mut args: Map<String, Value> = Map::new();
        for parameter in needs {
            match parameter.need {
                ParamNeed::Value {
                    function: dependency,
                    use_cache,
                } => {
                    // Boxed: an async fn that calls itself must hand back
                    // a sized future, and the graph walks inwards through
                    // this same recursion.
                    let value = Box::pin(self.resolve(&dependency, use_cache)).await?;
                    args.insert(parameter.name, value);
                }
                // The context and the plan cross as nulls: they are the
                // host's to fill in, because a Python context is Python's
                // to build.
                ParamNeed::Ctx | ParamNeed::Plan => {
                    args.insert(parameter.name, Value::Null);
                }
            }
        }

        // Phase two: the body runs with its arguments in place.
        let provided = match self
            .host
            .provide(function, Provision::Run(&args), &self.cx)
            .await?
        {
            Provisioned::Ready(provided) => provided,
            Provisioned::Needs(_) => {
                return Err(Failure::internal("a provider asked for its plan twice"));
            }
        };
        self.resolving.pop();

        if use_cache {
            self.cache.insert(key, provided.value.clone());
        }
        if let Some(disposer) = provided.disposer {
            self.exits.push(Pending { disposer });
        }
        Ok(provided.value)
    }

    /// Unwind every generator in reverse order and answer with the error
    /// to raise: the run's own failure, thrown into each generator at its
    /// `yield`, unless an unwind replaces it — Python's `aclose`, with the
    /// host implementing the throw over its own generators.
    pub async fn aclose(&mut self, mut error: Option<Failure>) -> Option<Failure> {
        while let Some(pending) = self.exits.pop() {
            // The run's failure, if there is one, goes into the
            // generator at its yield; an unwind failure replaces it.
            if let Err(failure) = (pending.disposer)(error.clone()).await {
                error = Some(failure);
            }
        }
        error
    }
}
