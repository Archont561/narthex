//! The conformance runner as an example (task-38): the suite is a file, and
//! running it is a program.
//!
//! `crates/narthex-core/tests/fixtures/pipeline/cases.json` is the suite the
//! two engines are held to: twenty-two cases, each one an application, a line,
//! and the answer Python's engine produced for them. This crate runs those
//! cases through the public authoring surface — no Python process, no test
//! harness, just [`run_with`](narthex::run_with) — and compares what came back
//! with what the suite recorded, so `cargo run -p conformance` answers whether the facade
//! still keeps its side of the bargain.
//!
//! The declarations are not copied: `crates/narthex/tests/support` is included
//! as a module by the shared runner, so this compares an implementation against
//! the suite and never two transcriptions of one. That is also why the suite
//! file is an argument rather than an `include_str!`: it belongs to another
//! crate, and a path into another package's sources is a workspace fact, not a
//! package one.
//!
//! Five channels are compared: the exit code, the records, both streams, and
//! what crossed the host in order. The recorded *document* is not:
//! it carries Python's `file`, `line` and `source`, which no Rust author has
//! (doc-19), and the pipeline suite compares it elsewhere.

// A `Failure` travels by value through the host's answer closure, as it does
// through every crossing the core and the crate's own tests carry.
#![allow(clippy::result_large_err)]

#[path = "../../../crates/narthex/tests/support/mod.rs"]
#[allow(dead_code)]
mod support;

#[doc(hidden)]
pub mod runner;

use narthex::serde_json::{Value, to_string};

use runner::{CaseOutcome, run_case};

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
    let suite = runner::parse_suite(text)?;
    let cases = runner::suite_cases(&suite)?;
    let mut verdicts = Vec::with_capacity(cases.len());
    for case in cases {
        match run_case(case)? {
            CaseOutcome::Completed { name, observation } => {
                let got = observation.into_value(&name);
                verdicts.push(compare_case(case, name, got));
            }
            CaseOutcome::Panicked { name, error } => {
                return Err(format!("{name}: {error}"));
            }
        }
    }
    Ok(verdicts)
}

/// Whether two recorded values have the same serialized JSON representation.
///
/// This deliberately retains the recorded runner's original comparison: JSON
/// object keys are compared in model/insertion order (decision-10), not sorted
/// as Python's live parity harness sorts them for its own differential report.
/// Changing this to `Value` equality would silently change that contract.
fn json_eq(left: &Value, right: &Value) -> bool {
    to_string(left).unwrap_or_default() == to_string(right).unwrap_or_default()
}

/// Compare one observation with the answer recorded for its case.
fn compare_case(case: &Value, name: String, got: Value) -> Verdict {
    let expected = case.get("expected").cloned().unwrap_or(Value::Null);
    let mut differing = Vec::new();
    for channel in CHANNELS {
        let want = expected.get(channel).cloned().unwrap_or(Value::Null);
        let have = got.get(channel).cloned().unwrap_or(Value::Null);
        if !json_eq(&want, &have) {
            differing.push(channel.to_string());
        }
    }
    Verdict { name, differing }
}

#[cfg(test)]
mod tests {
    use narthex::serde_json::from_str;

    use super::*;

    #[test]
    fn recorded_json_comparison_retains_model_field_order() {
        let left: Value = from_str(r#"{"first":1,"second":2}"#).expect("JSON parses");
        let right: Value = from_str(r#"{"second":2,"first":1}"#).expect("JSON parses");
        assert!(!json_eq(&left, &right));
    }
}
