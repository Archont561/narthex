//! Shared fixture parsing and execution for the recorded and live runners.
//!
//! Both frontends use the same strict case parser and the same Rust host
//! construction. They deliberately keep different result formats: the
//! recorded runner turns observations into verdicts, while the parity binary
//! serializes them for Python's differential harness.

use std::collections::HashMap;
use std::panic::{AssertUnwindSafe, catch_unwind};

use narthex::failures::Failure;
use narthex::host::{BufferSink, Capabilities};
use narthex::serde_json::{Value, from_str, json};
use narthex::{App, Line, Native, run_with};

use crate::support::{Trace, trace, try_app_for};

/// One successful Rust run, including the declaration document.
#[derive(Debug, Clone)]
pub struct Observation {
    exit_code: i32,
    records: Value,
    stdout: String,
    stderr: String,
    trace: Vec<String>,
    document: Value,
}

impl Observation {
    /// Serialize all six channels consumed by the live parity harness.
    pub fn into_value(self, name: &str) -> Value {
        json!({
            "name": name,
            "exit_code": self.exit_code,
            "records": self.records,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "trace": self.trace,
            "document": self.document,
        })
    }
}

/// The outcome of one case. A panic during the run is data for the live
/// harness; the recorded runner turns it into an error instead of hiding it.
#[derive(Debug, Clone)]
pub enum CaseOutcome {
    Completed {
        name: String,
        observation: Observation,
    },
    Panicked {
        name: String,
        error: String,
    },
}

impl CaseOutcome {
    /// Serialize the outcome in the shape expected by `narthex_repo.parity`.
    pub fn into_value(self) -> Value {
        match self {
            Self::Completed { name, observation } => observation.into_value(&name),
            Self::Panicked { name, error } => json!({ "name": name, "error": error }),
        }
    }
}

/// Parse a suite without imposing any case-specific policy.
pub fn parse_suite(text: &str) -> Result<Value, String> {
    from_str(text).map_err(|error| format!("the suite is not JSON: {error}"))
}

/// Return the suite's cases, refusing both a missing list and an empty suite.
pub fn suite_cases(suite: &Value) -> Result<&[Value], String> {
    let cases = suite
        .get("cases")
        .and_then(Value::as_array)
        .ok_or_else(|| "the suite has no cases".to_string())?;
    if cases.is_empty() {
        return Err("the suite has no cases".to_string());
    }
    Ok(cases)
}

/// The validated fields needed to construct one scripted host.
struct ParsedCase {
    name: String,
    argv: Vec<String>,
    env: HashMap<String, String>,
    caps: Capabilities,
    answers: Vec<(String, Value)>,
}

impl ParsedCase {
    fn parse(case: &Value) -> Result<Self, String> {
        let object = case
            .as_object()
            .ok_or_else(|| "a case must be an object".to_string())?;
        let name = object
            .get("name")
            .and_then(Value::as_str)
            .filter(|name| !name.is_empty())
            .ok_or_else(|| "a case has no name".to_string())?
            .to_string();

        let argv = match optional_array(object, "argv", &name)? {
            Some(values) => values
                .iter()
                .map(|token| {
                    token
                        .as_str()
                        .map(str::to_owned)
                        .ok_or_else(|| format!("case {name}: argv entries must be strings"))
                })
                .collect::<Result<Vec<String>, String>>()?,
            None => Vec::new(),
        };

        let env = match object.get("env") {
            None => HashMap::new(),
            Some(value) if value.is_null() => HashMap::new(),
            Some(value) => {
                let values = value
                    .as_object()
                    .ok_or_else(|| format!("case {name}: env must be an object"))?;
                values
                    .iter()
                    .map(|(key, value)| {
                        value
                            .as_str()
                            .map(|value| (key.clone(), value.to_owned()))
                            .ok_or_else(|| {
                                format!("case {name}: environment values must be strings")
                            })
                    })
                    .collect::<Result<HashMap<String, String>, String>>()?
            }
        };

        let script = match object.get("host") {
            None => None,
            Some(value) if value.is_null() => None,
            Some(value) => Some(
                value
                    .as_object()
                    .ok_or_else(|| format!("case {name}: host must be an object"))?,
            ),
        };
        let caps = match script {
            Some(script) => Capabilities {
                width: host_width(script, &name)?,
                color: false,
                tty: optional_bool(script, "tty", &name, false)?,
                unicode: true,
                interactive: optional_bool(script, "interactive", &name, false)?,
                cancelled: false,
            },
            None => Capabilities::default(),
        };
        let answers = match script {
            Some(script) => match optional_array(script, "answers", &name)? {
                Some(values) => values
                    .iter()
                    .map(|answer| {
                        let label =
                            answer.get("label").and_then(Value::as_str).ok_or_else(|| {
                                format!("case {name}: each answer needs a string label")
                            })?;
                        Ok((
                            label.to_owned(),
                            answer.get("value").cloned().unwrap_or(Value::Null),
                        ))
                    })
                    .collect::<Result<Vec<(String, Value)>, String>>()?,
                None => Vec::new(),
            },
            None => Vec::new(),
        };

        Ok(Self {
            name,
            argv,
            env,
            caps,
            answers,
        })
    }
}

/// An optional array field. Missing and null fields retain the fixture
/// format's empty default; a present value of the wrong type is an error.
fn optional_array<'a>(
    value: &'a narthex::serde_json::Map<String, Value>,
    key: &str,
    name: &str,
) -> Result<Option<&'a [Value]>, String> {
    match value.get(key) {
        None => Ok(None),
        Some(item) if item.is_null() => Ok(None),
        Some(item) => item
            .as_array()
            .map(|items| Some(items.as_slice()))
            .ok_or_else(|| format!("case {name}: {key} must be an array")),
    }
}

/// An optional boolean host field, with the same default as the fixture host.
fn optional_bool(
    value: &narthex::serde_json::Map<String, Value>,
    key: &str,
    name: &str,
    default: bool,
) -> Result<bool, String> {
    match value.get(key) {
        None => Ok(default),
        Some(item) if item.is_null() => Ok(default),
        Some(item) => item
            .as_bool()
            .ok_or_else(|| format!("case {name}: host.{key} must be a boolean")),
    }
}

/// The optional host width, checked rather than silently replaced when present.
fn host_width(
    script: &narthex::serde_json::Map<String, Value>,
    name: &str,
) -> Result<usize, String> {
    match script.get("width") {
        None => Ok(80),
        Some(item) if item.is_null() => Ok(80),
        Some(item) => item
            .as_u64()
            .and_then(|width| usize::try_from(width).ok())
            .ok_or_else(|| format!("case {name}: host.width must be a non-negative integer")),
    }
}

/// Extract the panic payload without losing the reference's error wording.
fn panic_detail(payload: Box<dyn std::any::Any + Send>) -> String {
    payload
        .downcast_ref::<String>()
        .cloned()
        .or_else(|| payload.downcast_ref::<&str>().map(|text| text.to_string()))
        .unwrap_or_else(|| "a non-string panic".to_string())
}

/// Execute an already validated case with its declared application.
fn execute(case: ParsedCase, app: App, trace: Trace) -> Result<CaseOutcome, String> {
    let ParsedCase {
        name,
        argv,
        env,
        caps,
        answers,
    } = case;
    let out = BufferSink::new();
    let err = BufferSink::new();
    let asked = trace.clone();
    let host = Native::new(&app, &out, &err)
        .caps(caps)
        .answer(move |question| {
            for (label, value) in &answers {
                if label == &question.label {
                    asked
                        .lock()
                        .expect("the trace is not poisoned")
                        .push(format!("ask {}", question.label));
                    return Ok(value.clone());
                }
            }
            Err(Failure::internal(format!(
                "no scripted answer for {:?}",
                question.label
            )))
        });

    // Only the engine run is caught here. Setup and harness bugs remain
    // visible instead of being mislabeled as behavioral differences.
    let outcome = catch_unwind(AssertUnwindSafe(|| {
        run_with(
            &host,
            &Line {
                argv: &argv,
                env: &env,
            },
        )
    }));

    match outcome {
        Ok(report) => {
            let crossed = trace
                .lock()
                .map(|lines| lines.clone())
                .map_err(|_| format!("case {name}: the trace is not poisoned"))?;
            Ok(CaseOutcome::Completed {
                name,
                observation: Observation {
                    exit_code: report.exit_code,
                    records: json!(report.records),
                    stdout: out.text(),
                    stderr: err.text(),
                    trace: crossed,
                    document: app.document().to_value(),
                },
            })
        }
        Err(payload) => Ok(CaseOutcome::Panicked {
            name,
            error: format!("the run panicked: {}", panic_detail(payload)),
        }),
    }
}

/// Parse and run one case through the public Rust facade.
pub fn run_case(case: &Value) -> Result<CaseOutcome, String> {
    let case = ParsedCase::parse(case)?;
    let trace = trace();
    let app =
        try_app_for(&case.name, &trace).map_err(|error| format!("case {}: {error}", case.name))?;
    execute(case, app, trace)
}

#[cfg(test)]
mod tests {
    use narthex::Command;
    use narthex::serde_json::json;

    use super::*;

    #[test]
    fn a_panicking_run_becomes_a_case_outcome() {
        let app = App::builder("demo")
            .command(Command::new("go").handler("test", "panic", |_| async {
                panic!("boom");
                #[allow(unreachable_code)]
                Ok(Value::Null)
            }))
            .build();
        let case = ParsedCase::parse(&json!({"name": "panic-test", "argv": ["go"]}))
            .expect("the test case parses");

        let outcome = execute(case, app, trace())
            .expect("the panic is an outcome")
            .into_value();
        assert_eq!(outcome["name"], "panic-test");
        assert_eq!(outcome["error"], "the run panicked: boom");
    }
}
