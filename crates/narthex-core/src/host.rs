//! The Host SPI: `call`, `provide` and `ask` — the three body crossings
//! (doc-13 §2.2, task-34).
//!
//! The core owns the pipeline; the host owns the bodies. Every piece of
//! Python-shaped work a run needs — handler and hook bodies, provider
//! construction, a prompt — crosses through one of those three methods.
//! Declaration metadata such as a default factory's private identity is a
//! separate, non-executing lookup; terminal facts and conversion use the
//! other host methods already defined here.
//!
//! **The GIL contract (doc-13 §5.1, task-34 AC#1).** A crossing into a
//! Python host holds the GIL for the duration of the Python call and
//! releases it before the returned future is awaited anywhere else: a
//! crossing is one `Python::attach` around one call, never a GIL held
//! across an await point. The core never assumes a particular host
//! language — the contract is what `narthex-py`'s Python host implements
//! and what its tests prove.

use std::collections::VecDeque;
use std::future::Future;
use std::pin::Pin;
use std::sync::{Arc, Mutex};

use serde_json::{Map, Value};

use crate::failures::Failure;
use crate::ir::model::Input;

/// A crossing's future: `Send`, because the pipeline is driven by any
/// executor that moves futures between threads.
pub type BoxFuture<'a, T> = Pin<Box<dyn Future<Output = T> + Send + 'a>>;

/// Where bytes go: the host owns its streams, as Python's `Host` protocol does.
pub trait Sink: Send + Sync {
    /// Append `bytes` to the stream.
    fn write(&self, bytes: &[u8]);
    /// Flush what has been written.
    fn flush(&self);
}

/// Where a session reads its lines: the input half of a host's streams.
///
/// The output half is [`Sink`], and a host answers [`Host::stdin`] with `None`
/// unless it opens a session, so a host that never does gains nothing to
/// implement (task-94).
pub trait LineSource: Send + Sync {
    /// One line without its terminator, or `None` at the end of input.
    fn read_line(&self, prompt: &str) -> Option<String>;

    /// True when a person is typing at a terminal: a session shows its prompt
    /// and edits the line, rather than running what a pipe already wrote.
    fn editing(&self) -> bool {
        false
    }
}

/// A source that answers from a script: the lines a test hands over, in order,
/// and then the end of input.
#[derive(Default)]
pub struct ScriptSource {
    lines: Mutex<VecDeque<String>>,
}

impl ScriptSource {
    /// One source over the given lines.
    pub fn new<I, S>(lines: I) -> Self
    where
        I: IntoIterator<Item = S>,
        S: Into<String>,
    {
        Self {
            lines: Mutex::new(lines.into_iter().map(Into::into).collect()),
        }
    }
}

impl LineSource for ScriptSource {
    fn read_line(&self, _prompt: &str) -> Option<String> {
        self.lines
            .lock()
            .expect("the script is not poisoned")
            .pop_front()
    }
}

/// A sink that collects everything written to it: the buffer a test or a
/// fixture run reads its stdout and stderr back from.
#[derive(Default)]
pub struct BufferSink {
    bytes: Mutex<Vec<u8>>,
}

impl BufferSink {
    /// One empty buffer.
    pub fn new() -> Self {
        Self::default()
    }

    /// Everything written so far, as lossy UTF-8 (the fixtures' streams are text).
    pub fn text(&self) -> String {
        String::from_utf8_lossy(&self.bytes.lock().expect("the buffer is not poisoned"))
            .into_owned()
    }

    /// Everything written so far, as bytes.
    pub fn bytes(&self) -> Vec<u8> {
        self.bytes
            .lock()
            .expect("the buffer is not poisoned")
            .clone()
    }
}

impl Sink for BufferSink {
    fn write(&self, bytes: &[u8]) {
        self.bytes
            .lock()
            .expect("the buffer is not poisoned")
            .extend_from_slice(bytes);
    }

    fn flush(&self) {}
}

/// What one run's terminal looks like: the same facts Python's `Host`
/// protocol answers for (`width`, `color`, `tty`, `unicode`, …).
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Capabilities {
    /// The width to lay text out for.
    pub width: usize,
    /// True when ANSI styles may be written.
    pub color: bool,
    /// True when a human reads stdout (a pipe gets the tab-separated view).
    pub tty: bool,
    /// True when box-drawing characters may be written.
    pub unicode: bool,
    /// True when a human can be asked.
    pub interactive: bool,
    /// True when the run has been asked to stop.
    pub cancelled: bool,
}

impl Default for Capabilities {
    fn default() -> Self {
        Self {
            width: 80,
            color: false,
            tty: false,
            unicode: true,
            interactive: false,
            cancelled: false,
        }
    }
}

/// The plan of one invocation: the steps a body declares, and the region they
/// belong to — Python's `Plan`, which arrives there by annotation.
///
/// [`Plan::step`] runs the body of a write in a real run and only records its
/// text in a dry run, so the declaration *is* the execution moment. When the
/// handler has ended the pipeline writes what was recorded: `would ...` lines
/// for a person, one `{"dry_run": true, "steps": [...]}` record under
/// `--json`.
#[derive(Debug, Clone, Default)]
pub struct Plan {
    dry_run: bool,
    steps: Arc<Mutex<Vec<String>>>,
}

impl Plan {
    /// The plan of a run that is (`dry_run`) or is not a dry run.
    pub fn new(dry_run: bool) -> Self {
        Self {
            dry_run,
            steps: Arc::default(),
        }
    }

    /// True under `--dry-run`: what Python's `ctx.dry` reads.
    pub fn dry_run(&self) -> bool {
        self.dry_run
    }

    /// Run one write, or record it instead: `None` in a dry run, where the
    /// body never ran and there is no result to name.
    pub fn step<R>(&self, text: impl Into<String>, body: impl FnOnce() -> R) -> Option<R> {
        if self.dry_run {
            self.record(text);
            return None;
        }
        Some(body())
    }

    /// Record one step without a body to run: what a body that decides its
    /// writes another way declares.
    pub fn record(&self, text: impl Into<String>) {
        if let Ok(mut steps) = self.steps.lock() {
            steps.push(text.into());
        }
    }

    /// The steps recorded so far, in the order they were declared.
    pub fn steps(&self) -> Vec<String> {
        match self.steps.lock() {
            Ok(steps) => steps.clone(),
            Err(poisoned) => poisoned.into_inner().clone(),
        }
    }
}

/// What every crossing is told about the run it is part of: the command
/// path, the dry-run flag, the terminal facts and the plan its writes are
/// declared in. The host fills its own context object (`ctx`) from what it
/// already knows — those slots cross as `null` and the host substitutes,
/// because a Python context is Python's to build; the plan is shared instead
/// of substituted, because both engines must see the same steps.
#[derive(Debug, Clone)]
pub struct Cx<'a> {
    /// True under `--dry-run`: the command declares its steps instead of running them.
    pub dry_run: bool,
    /// The path of the command being run, from the app's name down.
    pub path: &'a [String],
    /// The terminal facts of this run.
    pub caps: Capabilities,
    /// The invocation's plan: where a writing body declares its steps.
    pub plan: Plan,
    /// The inputs resolved so far, as `(name, source)` pairs. The source is
    /// the core's spelling (`argv`, `env`, `default`, `prompt`); the Python
    /// host translates `argv` to its public `token` word. Kept here rather
    /// than re-derived from a value, because a token can equal a default.
    pub origins: Vec<(String, String)>,
}

/// A hook's side of the chain: which half of it runs around the command.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum When {
    /// From the root app inwards, before any input is asked for.
    Before,
    /// From the innermost app outwards, when the command has ended.
    After,
}

/// What a `Function` is the body of.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum FunctionKind {
    /// The command's handler.
    Handler,
    /// An app hook.
    Hook(When),
    /// A DI provider.
    Provider,
    /// A registered renderer.
    Renderer,
}

/// One host-owned body, named the way the IR names it: module and
/// qualname, which is also the key the fixtures script hosts by.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Function {
    /// The function's module.
    pub module: String,
    /// The function's qualified name inside it.
    pub qualname: String,
    /// What the body is for.
    pub kind: FunctionKind,
}

impl Function {
    /// One function of `kind`.
    pub fn new(module: impl Into<String>, qualname: impl Into<String>, kind: FunctionKind) -> Self {
        Self {
            module: module.into(),
            qualname: qualname.into(),
            kind,
        }
    }

    /// The fixture key: `module:qualname`, whatever the body is for.
    pub fn key(&self) -> String {
        format!("{}:{}", self.module, self.qualname)
    }
}

/// How a question is asked: the prompt vocabulary of `PromptSpec`
/// (task-39's Python host draws these; a scripted host records them).
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum PromptKind {
    /// One line of text.
    Text,
    /// One line, echo off.
    Password,
    /// Yes or no.
    Confirm,
    /// One of the choices.
    Select,
    /// Several of the choices.
    Checkbox,
    /// One entry per line until an empty line.
    Lines,
}

impl PromptKind {
    /// The kind as the fixtures spell it.
    pub fn as_str(self) -> &'static str {
        match self {
            PromptKind::Text => "text",
            PromptKind::Password => "password",
            PromptKind::Confirm => "confirm",
            PromptKind::Select => "select",
            PromptKind::Checkbox => "checkbox",
            PromptKind::Lines => "lines",
        }
    }
}

/// One question for a person: what to ask, how to ask it, and what the
/// input was called. The answer comes back already converted — the host
/// applies the field's own conversion and rule, so it can ask again.
#[derive(Debug, Clone, PartialEq)]
pub struct Question {
    /// The label to put on the prompt: the field's `prompt`, its help, or the humanized name.
    pub label: String,
    /// How to ask it.
    pub kind: PromptKind,
    /// How the input is named in messages: `--state` or `<month>`.
    pub what: String,
    /// The choices, when the input has any.
    pub choices: Vec<Value>,
    /// The default to fall back to; `None` when the input is required.
    pub default: Option<Value>,
    /// The input's type name, as the IR spells it.
    pub r#type: String,
    /// True when the answer must not be echoed.
    pub secret: bool,
}

/// What a provider's body produced: its value, and how to unwind it when
/// the run ends. A generator provider hands back a disposer; a plain one
/// has none.
pub struct Provided {
    /// The value the provider yielded or returned.
    pub value: Value,
    /// The unwind of a generator provider (see `Disposer`).
    pub disposer: Option<Disposer>,
}

/// How a generator provider unwinds: the failure the run ended with, if
/// any, is thrown into the generator at its `yield`.
///
/// The contract mirrors Python's `Resolver.aclose`, and the host implements
/// it over its own generators: called with `Some(failure)`, it throws that
/// failure into the generator at the yield and answers `Ok(())` when the
/// generator swallowed it or finished — the run's error stands — or
/// `Err(other)` when unwinding raised, which replaces the run's error the
/// way an exception raised while unwinding does in Python. Called with
/// `None` (a clean run) it resumes the generator once, expecting it to
/// finish; a generator that yields again is the host's to refuse with
/// `dependency <name> yielded more than once`, which replaces whatever the
/// run was ending with, exactly as Python's `RuntimeError` does.
pub type Disposer =
    Box<dyn FnOnce(Option<Failure>) -> BoxFuture<'static, Result<(), Failure>> + Send + Sync>;

/// What a provider's body asks for, before it runs: the shape Python's
/// `_arguments` reads off the signature. The core resolves every `Value`
/// itself — through its own graph, cache and all — so a chain of providers
/// unwinds in the order Python's does, and only then calls `provide`.
#[derive(Debug, Clone, PartialEq)]
pub struct ProviderParam {
    /// The parameter's name, which is the keyword it is passed under.
    pub name: String,
    /// what the parameter needs.
    pub need: ParamNeed,
}

/// One provider parameter's need.
#[derive(Debug, Clone, PartialEq)]
pub enum ParamNeed {
    /// Another provider, resolved through the graph (`use_cache` as the caller asked).
    Value {
        /// The provider to resolve.
        function: Function,
        /// False for a fresh instance every time, as `Depends(..., use_cache=False)`.
        use_cache: bool,
    },
    /// The run's context, which crosses as `null` for the host to fill in.
    Ctx,
    /// The run's plan, which crosses as `null` for the host to fill in.
    Plan,
}

/// The two phases of one `provide` crossing.
///
/// The core asks first what the body needs (`Plan`), resolves those through
/// its own graph, then asks again with the arguments filled in (`Run`).
/// The plan phase reads a signature; it runs no body, so it leaves no trace
/// — Python's `inspect.signature` doesn't either.
#[derive(Debug, Clone, PartialEq)]
pub enum Provision<'a> {
    /// Phase one: what the provider's signature asks for.
    Plan,
    /// Phase two: the resolved arguments, as `name -> value`. `ctx` and
    /// `plan` parameters cross as `null`; the host substitutes its own.
    Run(&'a Map<String, Value>),
}

/// What a `provide` crossing answers with: the plan, or the produced value.
pub enum Provisioned {
    /// The signature's answer (phase one).
    Needs(Vec<ProviderParam>),
    /// The value the body produced (phase two).
    Ready(Provided),
}

/// Convert one raw token with the core's built-in codecs.
///
/// Embedding hosts can use this when they do not provide their own converter;
/// it is the same fallback as [`Host::convert`]'s default implementation.
pub fn convert_input(param: &Input, raw: &str, what: &str, item: bool) -> Result<Value, Failure> {
    let converted = if item {
        crate::argv::convert::for_item(param, raw, what)
    } else {
        crate::argv::convert::for_param(param, raw, what)
    };
    converted.map_err(|refusal| Failure::usage(refusal.message()))
}

/// The Host SPI: the three body crossings a run makes, plus terminal facts,
/// conversion and declaration metadata the pipeline itself reads.
///
/// Every method's future is `Send` so any executor can drive it; the GIL
/// contract above says what a Python implementation does inside one.
pub trait Host: Send + Sync {
    /// Where records and help are written.
    fn stdout(&self) -> &dyn Sink;
    /// Where failures, prompts' console and diagnostics are written.
    fn stderr(&self) -> &dyn Sink;
    /// The terminal facts of this run.
    fn capabilities(&self) -> Capabilities;

    /// Where a session reads its lines, when this host opens one (task-94).
    ///
    /// The default says the host has no session, so no existing host changes
    /// behaviour by not implementing it.
    fn stdin(&self) -> Option<&dyn LineSource> {
        None
    }

    /// The environment this run reads values from: what `$HOME`, `$SHELL` and
    /// the like name for a command that answers from them (task-94).
    ///
    /// The default is empty, so a host that carries no environment says so
    /// rather than reaching for the process's own.
    fn environment(&self) -> std::collections::HashMap<String, String> {
        std::collections::HashMap::new()
    }

    /// The directory this run is about: where a settings search starts, and what
    /// `--set` and the config files are resolved against (task-95).
    ///
    /// The default is none, so a host that carries no working directory says so
    /// rather than reaching for the process's own. Python reads `ctx.cwd`; this
    /// is its counterpart.
    fn working_directory(&self) -> Option<std::path::PathBuf> {
        None
    }

    /// The `--set` overrides this run carries, as the walk read them: the last
    /// layer of the settings order (task-95).
    ///
    /// The default is empty, which is what a run with no overrides carries.
    fn overrides(&self) -> Map<String, Value> {
        Map::new()
    }
    /// Apply the root switches: never prompt, write no styles.
    fn configure(&self, no_input: bool, no_color: bool);
    /// Leave the terminal clean: stop the progress lines and flush.
    fn finish(&self);

    /// True when the host loads the settings model itself. Python's Host does:
    /// it builds the invocation, and the invocation loads the model before any
    /// body runs (doc-31 §4). A host that cannot do that keeps the core's
    /// refusal for a document that declares settings, rather than running one
    /// silently without its model.
    fn settings_in_host(&self) -> bool {
        false
    }

    /// The private provider identity of an input's default factory, when the
    /// declaration has one. The public IR deliberately carries only the
    /// JSON default; this host-only lookup lets the pipeline resolve the
    /// factory through its normal dependency graph.
    fn default_factory(
        &self,
        _path: &[String],
        _param: &Input,
    ) -> Result<Option<Function>, Failure> {
        Ok(None)
    }

    /// Convert one raw token while the argv stage binds it.  The default is
    /// the core's built-in conversion; a Python host overrides this to use its
    /// registered converter and to preserve the declaration's own codec.
    /// `item` is true for one element of a repeatable input.
    fn convert(
        &self,
        _path: &[String],
        param: &Input,
        raw: &str,
        what: &str,
        item: bool,
    ) -> Result<Value, Failure> {
        convert_input(param, raw, what, item)
    }

    /// Draw one built-in terminal view. The default host keeps the core's
    /// layout; the Python host answers with its own `Output` port. This is a
    /// terminal-I/O crossing, not a second pipeline.
    fn view(&self, _value: &Value, _cx: &Cx<'_>) -> BoxFuture<'_, Result<Option<String>, Failure>> {
        Box::pin(async { Ok(None) })
    }

    /// Render one text help answer through the host's output port. The default
    /// host keeps the core's built-in help renderer.
    fn help(
        &self,
        _path: &[String],
        _asked: bool,
        _cx: &Cx<'_>,
    ) -> BoxFuture<'_, Result<Option<String>, Failure>> {
        Box::pin(async { Ok(None) })
    }

    /// **Crossing one — `call`.** Run one body (handler, hook or, later,
    /// renderer) with the arguments the pipeline built: inputs under
    /// their parameter names, dependency values under the provider's
    /// `module:qualname` (the IR names a dependency by its provider, and
    /// the host holds the callable that maps it onto its parameters),
    /// `ctx` and `plan` absent for the host to fill in. The GIL is held
    /// for the duration of the Python call.
    fn call(
        &self,
        function: &Function,
        args: Map<String, Value>,
        cx: &Cx<'_>,
    ) -> BoxFuture<'_, Result<Value, Failure>>;

    /// **Crossing two — `provide`.** Run one provider's body, in the two
    /// phases above. The GIL is held for the duration of each Python call
    /// — the signature read in `Plan`, the body in `Run`.
    fn provide(
        &self,
        function: &Function,
        phase: Provision<'_>,
        cx: &Cx<'_>,
    ) -> BoxFuture<'_, Result<Provisioned, Failure>>;

    /// **Crossing three — `ask`.** Put one question to the run's
    /// interactivity: the answer when a person can be asked, the default
    /// when there is one, otherwise the usage error Python's `Interaction`
    /// raises (`missing --state`). The GIL is held for the duration of the
    /// Python call.
    fn ask(&self, question: Question, cx: &Cx<'_>) -> BoxFuture<'_, Result<Value, Failure>>;
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_dry_run_records_the_step_and_runs_nothing() {
        let plan = Plan::new(true);
        assert!(plan.dry_run());
        let wrote = std::cell::Cell::new(false);
        let answered = plan.step("add an invoice", || {
            wrote.set(true);
            7
        });
        assert_eq!(answered, None);
        assert!(!wrote.get(), "a dry run must not run the write");
        assert_eq!(plan.steps(), ["add an invoice"]);
    }

    #[test]
    fn a_real_run_runs_the_step_and_records_nothing() {
        let plan = Plan::new(false);
        assert!(!plan.dry_run());
        assert_eq!(plan.step("add an invoice", || 7), Some(7));
        assert!(plan.steps().is_empty());
    }

    #[test]
    fn a_clone_shares_the_same_plan() {
        // The invocation's one plan reaches every crossing, so a step a hook
        // declares is a step the run writes.
        let plan = Plan::new(true);
        let other = plan.clone();
        other.step("send invoice 1", || ());
        assert_eq!(plan.steps(), ["send invoice 1"]);
    }
}
