//! Middleware: the hook chain that wraps every command (task-34 AC#3).
//!
//! Python has one wrapping mechanism — `@app.before` and `@app.after` —
//! and this is it, run to match: before hooks from the root app inwards,
//! after hooks from the innermost app outwards, a raising before hook
//! short-circuiting everything after it (the command is refused *before*
//! anything is asked), and after hooks running whether the command
//! succeeded, failed or was refused, seeing its outcome. The first failure
//! wins: a command that failed keeps its error when an after hook fails
//! too.
//!
//! Hook bodies cross `call` like any other host-owned function; the chain
//! itself — which hooks, in what order — is read from the IR here, so the
//! order cannot drift between implementations.

use serde_json::{Map, Value};

use crate::failures::Failure;
use crate::host::{Cx, Function, FunctionKind, Host, When};
use crate::ir::model::{Hook, Node};

/// The hooks that wrap one command, in the order they run.
pub struct Chain<'a> {
    /// Root inwards: what runs before any input is asked for.
    pub before: Vec<&'a Hook>,
    /// Innermost outwards: what runs when the command has ended.
    pub after: Vec<&'a Hook>,
}

/// The chain of `path`: every node from the root down to the one whose
/// command runs contributes its own hooks — a mounted command contributes
/// its parent's, because a mount is a declaration, not an app.
pub fn chain<'a>(root: &'a Node, path: &[String]) -> Chain<'a> {
    let mut before: Vec<&'a Hook> = Vec::new();
    let mut after: Vec<&'a Hook> = Vec::new();
    let mut current = root;
    collect(current, &mut before, &mut after);
    for word in path.iter().skip(1) {
        let Some(full) = &current.full else {
            break;
        };
        let Some(child) = full.apps.iter().find(|node| &node.name == word) else {
            // The last word names a mount (or nothing the walk already
            // refused): the chain ends at the node it hangs under.
            break;
        };
        current = child;
        collect(current, &mut before, &mut after);
    }
    // After hooks run innermost first: the accumulation above is root first.
    after.reverse();
    Chain { before, after }
}

/// One node's own hooks, split by their side of the command.
fn collect<'a>(node: &'a Node, before: &mut Vec<&'a Hook>, after: &mut Vec<&'a Hook>) {
    let Some(full) = &node.full else {
        return;
    };
    for hook in &full.hooks {
        if hook.when == "before" {
            before.push(hook);
        } else {
            after.push(hook);
        }
    }
}

/// The function a hook crosses as.
fn function(hook: &Hook) -> Function {
    let when = if hook.when == "before" {
        When::Before
    } else {
        When::After
    };
    Function::new(
        hook.module.clone().unwrap_or_default(),
        hook.qualname.clone().unwrap_or_default(),
        FunctionKind::Hook(when),
    )
}

/// The arguments every hook crossing carries: the context and the plan,
/// as nulls for the host to fill in — a Python context is Python's to
/// build. An after hook also gets the outcome, shaped as Python's
/// `Outcome` dataclass reads it.
fn arguments(outcome: Option<&Outcome>) -> Map<String, Value> {
    let mut args = Map::new();
    args.insert("ctx".to_string(), Value::Null);
    args.insert("plan".to_string(), Value::Null);
    if let Some(outcome) = outcome {
        args.insert("outcome".to_string(), outcome.to_value());
    }
    args
}

/// What an after hook is handed: how the command ended.
#[derive(Debug, Clone)]
pub struct Outcome {
    /// The exit code the run ended with when the hooks began.
    pub exit_code: i32,
    /// Everything the command wrote, in write order.
    pub records: Vec<Value>,
    /// The failure the command ended with, if any.
    pub error: Option<Failure>,
}

impl Outcome {
    /// The outcome as the crossing carries it.
    pub fn to_value(&self) -> Value {
        let error = match &self.error {
            Some(failure) => failure.body(),
            None => Value::Null,
        };
        serde_json::json!({
            "exit_code": self.exit_code,
            "records": self.records,
            "error": error,
        })
    }
}

/// Run the before hooks root inwards; the first refusal stops the chain
/// and the command with it (nothing is asked, nothing is built).
pub async fn run_before<H: Host>(hooks: &[&Hook], host: &H, cx: &Cx<'_>) -> Result<(), Failure> {
    for hook in hooks {
        host.call(&function(hook), arguments(None), cx).await?;
    }
    Ok(())
}

/// Run the after hooks innermost outwards, whatever the command did, and
/// answer with the first failure among them: Python's loop keeps the
/// run's own error and lets only an early hook's failure replace a
/// successful run's.
pub async fn run_after<H: Host>(
    hooks: &[&Hook],
    outcome: &Outcome,
    host: &H,
    cx: &Cx<'_>,
) -> Option<Failure> {
    let mut first: Option<Failure> = None;
    for hook in hooks {
        if let Err(failure) = host
            .call(&function(hook), arguments(Some(outcome)), cx)
            .await
            && first.is_none()
        {
            first = Some(failure);
        }
    }
    first
}
