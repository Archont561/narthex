//! Integration tests for the macro-based authoring surface.
//!
//! The binary has no library target, so include its app module to exercise the
//! exact declarations used by the executable rather than a test-only copy.

// The included app uses the facade's public `Result<_, Failure>` handlers.
#![allow(clippy::result_large_err)]

#[path = "../src/app.rs"]
mod app;

use app::ToolsApp;
use narthex::serde_json::{Value, json};

fn run(argv: &[&str]) -> (i32, Vec<Value>, String, String) {
    narthex::assert_run!(<ToolsApp as narthex::Application>::app(), argv)
}

#[test]
fn assert_run_checks_the_macro_declared_version_command() {
    narthex::assert_run!(
        <ToolsApp as narthex::Application>::app(),
        ["version"],
        0,
        vec![json!(env!("CARGO_PKG_VERSION"))],
        format!("{}\n", env!("CARGO_PKG_VERSION")),
        ""
    );
}

#[test]
fn attribute_and_declarative_parameter_macros_run() {
    let (code, records, _, _) = run(&["echo", "hello"]);
    assert_eq!(code, 0);
    assert_eq!(
        records,
        vec![json!({ "text": "hello", "punctuation": "world" })]
    );

    let (code, records, _, _) = run(&["declare", "--count", "3", "hello"]);
    assert_eq!(code, 0);
    assert_eq!(records, vec![json!({ "text": "hello", "count": 3 })]);
}

#[test]
fn schema_and_ir_macros_are_exercised() {
    let (code, records, _, _) = run(&["schema"]);
    assert_eq!(code, 0);
    assert_eq!(records, vec![json!({ "tag": "default" })]);

    let (code, records, _, _) = run(&["ir"]);
    assert_eq!(code, 0);
    assert_eq!(records.len(), 1);
    assert_eq!(records[0]["ir"], 1);
}

#[test]
fn failure_macros_use_their_framework_exit_codes() {
    for (kind, expected, message) in [
        ("usage", 2, "usage failure"),
        ("refused", 3, "refused failure"),
        ("not_found", 4, "not found failure"),
        ("conflict", 5, "conflict failure"),
    ] {
        let (code, _, _, err) = run(&["failure", kind]);
        assert_eq!(code, expected, "{kind}");
        assert!(err.contains(message), "{kind}: {err}");
    }
}
