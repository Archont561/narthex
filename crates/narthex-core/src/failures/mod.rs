//! Failures: the taxonomy of decision-7 in Rust -- the exit status a kind
//! carries, the JSON body one writes, and the nodes the text report draws
//! (task-32).
//!
//! Python's `core/errors.py` declares the kinds and `output/failures.py`
//! prints them; this module is the same answers as data. Nothing here writes
//! anywhere: a failure is a value the caller reports, and producing one
//! needs no provider, host or terminal.

use serde_json::{Value, json};

/// The statuses the engine itself answers with: success and help, a usage
/// error, an interrupt, and a closed pipe. An app's own failure may not take
/// one of them, or a caller could not tell its failure from the framework's.
pub const OWED_CODES: [i32; 4] = [0, 2, 130, 141];

/// One failure as the taxonomy holds it: its kind, the name of the type that
/// raised it, the message it carries, the exit status, the optional hint, and
/// the optional cause the text report names after `caused by`.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Failure {
    pub kind: String,
    pub code: String,
    pub message: String,
    pub exit_code: i32,
    pub hint: Option<String>,
    /// The cause as `(type name, message)`, when the failure has one.
    pub cause: Option<(String, String)>,
    /// The lines of a startup failure, which the text report nests under
    /// `startup failed` instead of showing as one message.
    pub startup: Option<Vec<String>>,
    /// True for a failure the framework did not raise: its text report
    /// labels the message with the type's name.
    pub foreign: bool,
    /// Records a silent exit has already decided to emit before reporting its
    /// status. This is used by commands that produce a report and then exit
    /// nonzero; ordinary failures leave it empty.
    pub records: Vec<Value>,
}

impl Failure {
    /// A failure of the given kind, with the status that kind carries.
    fn of(kind: &str, code: &str, message: impl Into<String>, exit_code: i32) -> Self {
        Failure {
            kind: kind.to_string(),
            code: code.to_string(),
            message: message.into(),
            exit_code,
            hint: None,
            cause: None,
            startup: None,
            foreign: false,
            records: Vec::new(),
        }
    }

    /// Bad argv, a missing input or an invalid value: exit 2.
    pub fn usage(message: impl Into<String>) -> Self {
        Self::of("usage", "UsageError", message, 2)
    }

    /// A gate said no: exit 3.
    pub fn refused(message: impl Into<String>) -> Self {
        Self::of("refused", "Refused", message, 3)
    }

    /// Something the command needs does not exist: exit 4.
    pub fn not_found(message: impl Into<String>) -> Self {
        Self::of("not_found", "NotFound", message, 4)
    }

    /// The current state does not allow the operation: exit 5.
    pub fn conflict(message: impl Into<String>) -> Self {
        Self::of("conflict", "Conflict", message, 5)
    }

    /// The base failure: a bug, exit 1.
    pub fn internal(message: impl Into<String>) -> Self {
        Self::of("internal", "NarthexError", message, 1)
    }

    /// The declarations do not build a valid command tree: every problem at
    /// once, exit 1 (Python's `StartupError`).
    pub fn startup(errors: Vec<String>) -> Self {
        let message = format!(
            "startup failed:\n{}",
            errors
                .iter()
                .map(|error| format!("  - {error}"))
                .collect::<Vec<_>>()
                .join("\n")
        );
        let mut failure = Self::of("internal", "StartupError", message, 1);
        failure.startup = Some(errors);
        failure
    }

    /// An interrupt: exit 130, and its own kind and words.
    pub fn interrupted() -> Self {
        Self::of("interrupted", "KeyboardInterrupt", "interrupted", 130)
    }

    /// A closed pipe: exit 141, printed by nobody (Python's `report` returns
    /// before it writes).
    pub fn closed_pipe() -> Self {
        Self::of("internal", "BrokenPipeError", "Broken pipe", 141)
    }

    /// A plain `SystemExit`: the status it carries, and no words of its own
    /// -- the report returns before it writes, as Python's does, so only the
    /// status is the answer here (the fixtures pin just that).
    pub fn exiting(exit_code: i32) -> Self {
        Self::of("internal", "SystemExit", "", exit_code)
    }

    /// A plain `SystemExit` with records to write before the status is
    /// returned. The pipeline emits these through the command's normal output
    /// path, then suppresses the failure report just as it does for `SystemExit`.
    pub fn exiting_with_records(exit_code: i32, records: Vec<Value>) -> Self {
        let mut failure = Self::exiting(exit_code);
        failure.records = records;
        failure
    }

    /// An app's own failure: any status the engine does not own. A status it
    /// does own is refused the way the declaration-time check refuses it.
    pub fn custom(
        code: &str,
        exit_code: i32,
        message: impl Into<String>,
    ) -> Result<Self, DeclaredStatusError> {
        if OWED_CODES.contains(&exit_code) {
            return Err(DeclaredStatusError {
                code: code.to_string(),
                exit_code,
            });
        }
        Ok(Self::of("internal", code, message, exit_code))
    }

    /// A plain exception from a handler: internal, and labeled with its type
    /// name in the text report.
    pub fn foreign(type_name: &str, message: impl Into<String>) -> Self {
        let mut failure = Self::of("internal", type_name, message, 1);
        failure.foreign = true;
        failure
    }

    /// The failure with a hint beside its message.
    pub fn with_hint(mut self, hint: impl Into<String>) -> Self {
        self.hint = Some(hint.into());
        self
    }

    /// The failure with the cause the text report names after `caused by`.
    pub fn with_cause(mut self, type_name: &str, message: impl Into<String>) -> Self {
        self.cause = Some((type_name.to_string(), message.into()));
        self
    }

    /// The JSON body of the failure: kind, code, message, exit code, and the
    /// hint when there is one, in that order (Python's `failure_body`).
    pub fn body(&self) -> Value {
        let mut body = json!({
            "kind": self.kind,
            "code": self.code,
            "message": self.message,
            "exit_code": self.exit_code,
        });
        if let Some(hint) = &self.hint {
            body["hint"] = Value::String(hint.clone());
        }
        body
    }

    /// The message the text report puts under `error`: the failure's own,
    /// labeled with the type name when the framework did not raise it.
    pub fn text_error(&self) -> String {
        if self.foreign {
            format!("{}: {}", self.code, self.message)
        } else {
            self.message.clone()
        }
    }

    /// The failure as the text report's nodes: `error` first, then `hint`
    /// and `caused by` when there are any -- or the one word `interrupted`
    /// for an interrupt (Python's `_failure_nodes`, with no context to hand
    /// a renderer).
    pub fn nodes(&self) -> Value {
        if self.kind == "interrupted" {
            return json!(["interrupted"]);
        }
        if let Some(errors) = &self.startup {
            let nested: Vec<&String> = errors.iter().collect();
            return json!({"error": {"startup failed": nested}});
        }
        let mut nodes = json!({"error": self.text_error()});
        if let Some(hint) = &self.hint {
            nodes["hint"] = Value::String(hint.clone());
        }
        if let Some((type_name, message)) = &self.cause {
            nodes["caused by"] = Value::String(format!("{type_name}: {message}"));
        }
        nodes
    }
}

/// An app's own failure declared with a status the engine answers with:
/// refused at declaration time, so the mistake is seen while the app is
/// written rather than when a user hits that path (Python's
/// `NarthexError.__init_subclass__` refusal, as data).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct DeclaredStatusError {
    pub code: String,
    pub exit_code: i32,
}

impl std::fmt::Display for DeclaredStatusError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        let what = match self.exit_code {
            0 => "success and help",
            2 => "a usage error",
            130 => "an interrupt",
            141 => "a closed pipe",
            _ => unreachable!("only the owed codes are refused"),
        };
        write!(
            f,
            "{name}.exit_code is {exit}, which is what the framework exits with for {what}; \
             choose another code, or 1 for a failure the framework has no category for",
            name = self.code,
            exit = self.exit_code,
            what = what,
        )
    }
}
