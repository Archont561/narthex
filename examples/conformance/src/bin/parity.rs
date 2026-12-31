//! The Rust side of the differential harness (task-37): every case the
//! reference suite carries, run through the facade's own `run_with` here
//! and printed as the JSON the harness diffs against Python's live
//! answers.
//!
//! The apps are not copied: `tests/support/mod.rs` is included as a
//! module, the same declarations the task-35 suite replays, so the
//! harness compares two implementations and never two transcriptions of
//! one. The suite file is an argument rather than an `include_str!`
//! because it lives in another crate, and an `include_str!` across a
//! crate boundary would not survive `cargo package` (task-38).
//!
//! What one case answers: the exit code, the records, both streams, the
//! trace of what crossed and the document the declarations assemble --
//! the four channels task-37's acceptance criteria name, read from the
//! run itself instead of from the fixture's recorded copy.

// A `Failure` travels by value through the host's answer closure, as it does
// through every crossing the core and the reference suite carry -- the same
// allow, for the same reason.
#![allow(clippy::result_large_err)]

// Every declaration in `tests/support` is reached by at least one case or
// by the suite's assertions; this runner reaches a subset of them, and a
// lint that called the rest unused would be asking for them deleted.
#[path = "../../../../crates/narthex/tests/support/mod.rs"]
#[allow(dead_code)]
mod support;

use std::collections::HashMap;
use std::panic::{AssertUnwindSafe, catch_unwind};

use narthex::failures::Failure;
use narthex::host::{BufferSink, Capabilities};
use narthex::serde_json::{Value, from_str, json, to_string};
use narthex::{Line, Native, run_with};

use support::{app_for, trace};

/// One case's JSON from the suite file, or a usage refusal.
fn suite() -> Value {
    let Some(path) = std::env::args().nth(1) else {
        eprintln!("usage: parity <cases.json>");
        std::process::exit(2);
    };
    let text = std::fs::read_to_string(&path).unwrap_or_else(|error| {
        eprintln!("parity: cannot read {path}: {error}");
        std::process::exit(2);
    });
    from_str(&text).unwrap_or_else(|error| {
        eprintln!("parity: cannot parse {path}: {error}");
        std::process::exit(2);
    })
}

fn main() {
    let suite = suite();
    let cases = suite
        .get("cases")
        .and_then(Value::as_array)
        .expect("the suite holds a list of cases");
    let ran: Vec<Value> = cases.iter().map(run_one).collect();
    println!(
        "{}",
        to_string(&json!({ "cases": ran })).expect("the artifacts serialize")
    );
}

/// The tokens of a case's command line.
fn argv_of(case: &Value) -> Vec<String> {
    case.get("argv")
        .and_then(Value::as_array)
        .map(|argv| {
            argv.iter()
                .map(|token| token.as_str().expect("a token").to_owned())
                .collect()
        })
        .unwrap_or_default()
}

/// The variables a case's line carries.
fn env_of(case: &Value) -> HashMap<String, String> {
    case.get("env")
        .and_then(Value::as_object)
        .map(|env| {
            env.iter()
                .map(|(key, value)| {
                    (
                        key.clone(),
                        value.as_str().expect("an environment value").to_owned(),
                    )
                })
                .collect()
        })
        .unwrap_or_default()
}

/// One case, run through the facade, as the harness reads it.
fn run_one(case: &Value) -> Value {
    let name = case
        .get("name")
        .and_then(Value::as_str)
        .unwrap_or("<unnamed>");
    let script = case.get("host").cloned().unwrap_or(Value::Null);
    let caps = Capabilities {
        width: script.get("width").and_then(Value::as_u64).unwrap_or(80) as usize,
        color: false,
        tty: script.get("tty").and_then(Value::as_bool).unwrap_or(false),
        unicode: true,
        interactive: script
            .get("interactive")
            .and_then(Value::as_bool)
            .unwrap_or(false),
        cancelled: false,
    };
    let answers: Vec<(String, Value)> = script
        .get("answers")
        .and_then(Value::as_array)
        .map(|answers| {
            answers
                .iter()
                .map(|answer| {
                    (
                        answer
                            .get("label")
                            .and_then(Value::as_str)
                            .expect("the answer's label")
                            .to_owned(),
                        answer.get("value").cloned().unwrap_or(Value::Null),
                    )
                })
                .collect()
        })
        .unwrap_or_default();

    let argv = argv_of(case);
    let env = env_of(case);
    let trace = trace();
    let app = app_for(name, &trace);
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

    // The reference never panics; a run that does is a difference the
    // harness has to see as data, not as a missing case.
    let outcome = catch_unwind(AssertUnwindSafe(|| {
        run_with(
            &host,
            &Line {
                argv: &argv,
                env: &env,
            },
        )
    }));
    let crossed = std::mem::take(&mut *trace.lock().expect("the trace is not poisoned"));

    match outcome {
        Ok(report) => json!({
            "name": name,
            "exit_code": report.exit_code,
            "records": report.records,
            "stdout": out.text(),
            "stderr": err.text(),
            "trace": crossed,
            "document": app.document().to_value(),
        }),
        Err(payload) => {
            let detail = payload
                .downcast_ref::<String>()
                .cloned()
                .or_else(|| payload.downcast_ref::<&str>().map(|text| text.to_string()))
                .unwrap_or_else(|| "a non-string panic".to_string());
            json!({
                "name": name,
                "error": format!("the run panicked: {detail}"),
            })
        }
    }
}
