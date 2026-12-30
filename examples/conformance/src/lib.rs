//! The conformance runner as an example (task-38): the suite is a file, and
//! running it is a program.
//!
//! `crates/narthex-core/tests/fixtures/pipeline/cases.json` is the suite the
//! two engines are held to: twenty-two cases, each one an application, a line,
//! and the answer Python's engine produced for them. This crate runs those
//! cases through the public authoring surface — no Python process, no test
//! harness, just [`run_with`] — and compares what came back with what the
//! suite recorded, so `cargo run -p conformance` answers whether the facade
//! still keeps its side of the bargain.
//!
//! The declarations are not copied: `crates/narthex/tests/support` is included
//! as a module, the way the crate's own parity example includes it, so this
//! compares an implementation against the suite and never two transcriptions
//! of one. That is also why the suite file is an argument rather than an
//! `include_str!`: it belongs to another crate, and a path into another
//! package's sources is a workspace fact, not a package one.
//!
//! Four channels are compared, and the trace: the exit code, the records, both
//! streams, and what crossed the host in order. The recorded *document* is not:
//! it carries Python's `file`, `line` and `source`, which no Rust author has
//! (doc-19), and the pipeline suite compares it elsewhere.

// A `Failure` travels by value through the host's answer closure, as it does
// through every crossing the core and the crate's own tests carry.
#![allow(clippy::result_large_err)]

#[path = "../../../crates/narthex/tests/support/mod.rs"]
#[allow(dead_code)]
mod support;

use std::collections::HashMap;

use narthex::failures::Failure;
use narthex::host::{BufferSink, Capabilities};
use narthex::serde_json::{Value, from_str, json, to_string};
use narthex::{Line, Native, run_with};

use support::{app_for, trace};

/// What both sides are asked to agree on, in the order the verdict names them.
pub const CHANNELS: [&str; 5] = ["exit_code", "records", "stdout", "stderr", "trace"];

/// One case's verdict: what differed, empty when the answer matched.
#[derive(Debug, Clone)]
pub struct Verdict {
    /// The case's name in the suite.
    pub name: String,
    /// The channels that disagree, in [`CHANNELS`] order.
    pub differing: Vec<String>,
}

impl Verdict {
    /// Whether the case answered what the suite recorded.
    pub fn identical(&self) -> bool {
        self.differing.is_empty()
    }
}

/// Run every case the suite carries, in the order it carries them.
pub fn run(text: &str) -> Result<Vec<Verdict>, String> {
    let suite: Value = from_str(text).map_err(|error| format!("the suite is not JSON: {error}"))?;
    let cases = suite
        .get("cases")
        .and_then(Value::as_array)
        .ok_or_else(|| "the suite has no cases".to_string())?;
    let mut verdicts = Vec::with_capacity(cases.len());
    for case in cases {
        verdicts.push(run_case(case)?);
    }
    Ok(verdicts)
}

/// Run one case and answer what it differed on.
fn run_case(case: &Value) -> Result<Verdict, String> {
    let name = case
        .get("name")
        .and_then(Value::as_str)
        .ok_or_else(|| "a case has no name".to_string())?
        .to_string();
    let argv: Vec<String> = case
        .get("argv")
        .and_then(Value::as_array)
        .map(|argv| {
            argv.iter()
                .filter_map(Value::as_str)
                .map(str::to_string)
                .collect()
        })
        .unwrap_or_default();
    let env: HashMap<String, String> = case
        .get("env")
        .and_then(Value::as_object)
        .map(|env| {
            env.iter()
                .map(|(key, value)| (key.clone(), value.as_str().unwrap_or_default().to_string()))
                .collect()
        })
        .unwrap_or_default();
    let script = case.get("host").cloned().unwrap_or(Value::Null);
    let width = script.get("width").and_then(Value::as_u64);
    let caps = Capabilities {
        width: width.unwrap_or(80) as usize,
        color: false,
        tty: script.get("tty").and_then(Value::as_bool).unwrap_or(false),
        unicode: true,
        interactive: script
            .get("interactive")
            .and_then(Value::as_bool)
            .unwrap_or(false),
        cancelled: false,
    };
    // The answers a person would give, in the order the case scripts them.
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
                            .unwrap_or_default()
                            .to_string(),
                        answer.get("value").cloned().unwrap_or(Value::Null),
                    )
                })
                .collect()
        })
        .unwrap_or_default();

    let trace = trace();
    let app = app_for(&name, &trace);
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

    let report = run_with(
        &host,
        &Line {
            argv: &argv,
            env: &env,
        },
    );
    let crossed = trace.lock().map(|lines| lines.clone()).unwrap_or_default();
    let got = json!({
        "exit_code": report.exit_code,
        "records": report.records,
        "stdout": out.text(),
        "stderr": err.text(),
        "trace": crossed,
    });

    let expected = case.get("expected").cloned().unwrap_or(Value::Null);
    let mut differing = Vec::new();
    for channel in CHANNELS {
        let want = expected.get(channel).cloned().unwrap_or(Value::Null);
        let have = got.get(channel).cloned().unwrap_or(Value::Null);
        let want = to_string(&want).unwrap_or_default();
        let have = to_string(&have).unwrap_or_default();
        if want != have {
            differing.push(channel.to_string());
        }
    }
    Ok(Verdict { name, differing })
}
