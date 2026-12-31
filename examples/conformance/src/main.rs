//! The runner's command line: one suite file, one verdict, one exit code.
//! Malformed input and unreadable files are usage errors (exit 2).

use std::path::PathBuf;
use std::process::ExitCode;

use conformance::run;

/// The suite the engine's own tests replay, relative to this crate.
fn default_suite() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("../../crates/narthex-core/tests/fixtures/pipeline/cases.json")
}

fn main() -> ExitCode {
    let path = std::env::args()
        .nth(1)
        .map(PathBuf::from)
        .unwrap_or_else(default_suite);
    let text = match std::fs::read_to_string(&path) {
        Ok(text) => text,
        Err(error) => {
            eprintln!("conformance: cannot read {}: {error}", path.display());
            return ExitCode::from(2);
        }
    };
    let verdicts = match run(&text) {
        Ok(verdicts) => verdicts,
        Err(error) => {
            eprintln!("conformance: {error}");
            return ExitCode::from(2);
        }
    };
    let mut failed = 0;
    for verdict in &verdicts {
        if !verdict.differing.is_empty() {
            failed += 1;
            eprintln!(
                "conformance: {} differs on {}",
                verdict.name,
                verdict.differing.join(", ")
            );
        }
    }
    if failed > 0 {
        eprintln!("conformance: {failed} of {} case(s) differ", verdicts.len());
        return ExitCode::FAILURE;
    }
    println!("conformance: {} case(s) identical", verdicts.len());
    ExitCode::SUCCESS
}
