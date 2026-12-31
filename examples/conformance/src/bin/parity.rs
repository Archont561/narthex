//! The Rust side of the differential harness (task-37): every case the
//! reference suite carries, run through the shared runner and printed as the
//! JSON the Python harness diffs against live reference answers.
//!
//! The fixture declarations remain in `crates/narthex/tests/support`; the
//! shared library runner includes them, so this compares two implementations
//! and never two transcriptions of one. The suite file is an argument rather
//! than an `include_str!` because it lives in another crate, and an
//! `include_str!` across a crate boundary would not survive `cargo package`.
//!
//! Each successful case answers with its name, exit code, records, both
//! streams, trace, and document. A run panic is returned as an error object so
//! the differential harness can report it as a difference instead of losing
//! the case.

use std::process::ExitCode;

use conformance::runner::{parse_suite, run_case, suite_cases};
use narthex::serde_json::{Value, json, to_string};

/// Read and parse the suite named on the command line.
fn suite() -> Result<Value, String> {
    let Some(path) = std::env::args().nth(1) else {
        return Err("usage: parity <cases.json>".to_string());
    };
    let text = std::fs::read_to_string(&path)
        .map_err(|error| format!("parity: cannot read {path}: {error}"))?;
    parse_suite(&text).map_err(|error| format!("parity: cannot parse {path}: {error}"))
}

fn main() -> ExitCode {
    let suite = match suite() {
        Ok(suite) => suite,
        Err(error) => {
            eprintln!("{error}");
            return ExitCode::from(2);
        }
    };
    let cases = match suite_cases(&suite) {
        Ok(cases) => cases,
        Err(error) => {
            eprintln!("parity: {error}");
            return ExitCode::from(2);
        }
    };

    let mut ran = Vec::with_capacity(cases.len());
    for case in cases {
        match run_case(case) {
            Ok(outcome) => ran.push(outcome.into_value()),
            Err(error) => {
                eprintln!("parity: {error}");
                return ExitCode::from(2);
            }
        }
    }
    println!(
        "{}",
        to_string(&json!({ "cases": ran })).expect("the artifacts serialize")
    );
    ExitCode::SUCCESS
}
