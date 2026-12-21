//! The help-and-errors stage runner (task-32): the fixtures, executed
//! without a full app behind them.
//!
//! Two families under `tests/fixtures/`, one job each:
//!
//! * `help/cases.json` holds each app's manifest beside the context, the
//!   built-in template's bytes and the wrap of those bytes for every width
//!   the fixtures pin -- what `narthex.output.help` and
//!   `narthex.output.rich` answer for that node;
//! * `errors/cases.json` holds one case per failure kind: the spec that
//!   builds it, the exit status, the JSON body and the text-report nodes --
//!   what `exit_code_of`, `failure_body` and `_failure_nodes` answer.
//!
//! The expectations are the Python reference's answers (see
//! `tests/fixtures/help_fixtures.py`), so this runner judges Rust against
//! Python, not against a re-reading of the spec. The freshness test is
//! `tools/tests/test_help_fixtures.py`.

use std::collections::HashMap;
use std::fs;
use std::path::Path;

use narthex_core::failures::Failure;
use narthex_core::help;
use narthex_core::ir::{self, Node};
use serde_json::Value;

fn fixtures() -> std::path::PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("tests")
        .join("fixtures")
}

fn load(kind: &str) -> Value {
    let path = fixtures().join(kind).join("cases.json");
    let text = fs::read_to_string(&path).expect("the fixture is readable");
    serde_json::from_str(&text).expect("the fixture is JSON")
}

/// The trees the help cases read, by the name the cases give them.
fn trees(documents: &Value) -> HashMap<String, Node> {
    documents
        .as_object()
        .expect("documents is an object")
        .iter()
        .map(|(name, text)| {
            let text = text.as_str().expect("a manifest is text");
            let document =
                ir::read_document(text).unwrap_or_else(|error| panic!("{name} reads: {error}"));
            assert!(
                document.node.problems.is_empty(),
                "{name} has no problems to help against"
            );
            (name.clone(), document.node)
        })
        .collect()
}

#[test]
fn every_node_renders_the_help_the_reference_renders() {
    eprintln!("=== help::every_node_renders_the_help_the_reference_renders banner 0");
    eprintln!("=== help::every_node_renders_the_help_the_reference_renders banner 1");
    eprintln!("=== help::every_node_renders_the_help_the_reference_renders banner 2");
    eprintln!("=== help::every_node_renders_the_help_the_reference_renders banner 3");
    eprintln!("=== help::every_node_renders_the_help_the_reference_renders banner 4");
    eprintln!("=== help::every_node_renders_the_help_the_reference_renders banner 5");
    eprintln!("=== help::every_node_renders_the_help_the_reference_renders banner 6");
    eprintln!("=== help::every_node_renders_the_help_the_reference_renders banner 7");
    eprintln!("=== help::every_node_renders_the_help_the_reference_renders banner 8");
    eprintln!("=== help::every_node_renders_the_help_the_reference_renders banner 9");
    eprintln!("=== help::every_node_renders_the_help_the_reference_renders banner 10");
    eprintln!("=== help::every_node_renders_the_help_the_reference_renders banner 11");
    eprintln!("=== help::every_node_renders_the_help_the_reference_renders banner 12");
    eprintln!("=== help::every_node_renders_the_help_the_reference_renders banner 13");
    eprintln!("=== help::every_node_renders_the_help_the_reference_renders banner 14");
    let fixture = load("help");
    let trees = trees(&fixture["documents"]);
    let cases = fixture["cases"].as_array().expect("a list of cases");
    assert!(!cases.is_empty(), "the fixtures have help cases");
    for case in cases {
        let app = case["app"].as_str().expect("an app name");
        let path: Vec<String> = case["path"]
            .as_array()
            .expect("a path")
            .iter()
            .map(|step| step.as_str().expect("a path word").to_string())
            .collect();
        let label = format!("{app} {}", path.join(" "));

        let context = help::context(&trees[app], &path);
        let got = context.to_value();
        assert_eq!(
            got.to_string(),
            case["context"].to_string(),
            "{label}: the context differs"
        );

        let rendered = help::render(&context);
        assert_eq!(
            rendered,
            case["rendered"].as_str().expect("rendered text"),
            "{label}: the template differs"
        );

        let wrapped = case["wrapped"].as_object().expect("widths");
        for (width, expect) in wrapped {
            let width: usize = width.parse().expect("a width");
            assert_eq!(
                help::wrap(&rendered, width),
                expect.as_str().expect("wrapped text"),
                "{label}: the wrap at {width} differs"
            );
        }
    }
}

/// Build the failure a case names, the way the spec describes it.
fn failure(spec: &Value) -> Result<Failure, narthex_core::failures::DeclaredStatusError> {
    let message = spec["message"].as_str().unwrap_or("");
    let hint = spec["hint"].as_str();
    let built = match spec["type"].as_str().expect("a spec type") {
        "usage" => Ok(Failure::usage(message)),
        "refused" => Ok(Failure::refused(message)),
        "not_found" => Ok(Failure::not_found(message)),
        "conflict" => Ok(Failure::conflict(message)),
        "error" => Ok(Failure::internal(message)),
        "startup" => {
            let errors: Vec<String> = spec["errors"]
                .as_array()
                .expect("the problems")
                .iter()
                .map(|error| error.as_str().expect("a problem").to_string())
                .collect();
            Ok(Failure::startup(errors))
        }
        "interrupt" => Ok(Failure::interrupted()),
        "pipe" => Ok(Failure::closed_pipe()),
        // `SystemExit(None)` is exit 0, the way the reference reads it.
        "system_exit" => Ok(Failure::exiting(
            spec["code"].as_i64().map_or(0, |code| code as i32),
        )),
        "custom" => Failure::custom(
            spec["code_name"].as_str().expect("a type name"),
            spec["exit"].as_i64().expect("a status") as i32,
            message,
        ),
        "foreign" => Ok(Failure::foreign(
            spec["code_name"].as_str().expect("a type name"),
            message,
        )),
        "caused" => {
            let leaf = failure(&spec["leaf"])?;
            let cause = failure(&spec["cause"])?;
            Ok(leaf.with_cause(&cause.code, cause.message))
        }
        "owed" => Failure::custom(
            spec["code_name"].as_str().expect("a type name"),
            spec["exit"].as_i64().expect("a status") as i32,
            "declared",
        ),
        other => panic!("no failure built from the spec type {other}"),
    };
    let mut built = built?;
    if let Some(hint) = hint {
        built = built.with_hint(hint);
    }
    Ok(built)
}

#[test]
fn every_failure_kind_carries_the_status_and_body_of_the_reference() {
    eprintln!("=== help::every_failure_kind_carries_the_status_and_body_of_the_reference banner 0");
    eprintln!("=== help::every_failure_kind_carries_the_status_and_body_of_the_reference banner 1");
    eprintln!("=== help::every_failure_kind_carries_the_status_and_body_of_the_reference banner 2");
    eprintln!("=== help::every_failure_kind_carries_the_status_and_body_of_the_reference banner 3");
    eprintln!("=== help::every_failure_kind_carries_the_status_and_body_of_the_reference banner 4");
    eprintln!("=== help::every_failure_kind_carries_the_status_and_body_of_the_reference banner 5");
    eprintln!("=== help::every_failure_kind_carries_the_status_and_body_of_the_reference banner 6");
    eprintln!("=== help::every_failure_kind_carries_the_status_and_body_of_the_reference banner 7");
    eprintln!("=== help::every_failure_kind_carries_the_status_and_body_of_the_reference banner 8");
    eprintln!("=== help::every_failure_kind_carries_the_status_and_body_of_the_reference banner 9");
    eprintln!(
        "=== help::every_failure_kind_carries_the_status_and_body_of_the_reference banner 10"
    );
    eprintln!(
        "=== help::every_failure_kind_carries_the_status_and_body_of_the_reference banner 11"
    );
    eprintln!(
        "=== help::every_failure_kind_carries_the_status_and_body_of_the_reference banner 12"
    );
    eprintln!(
        "=== help::every_failure_kind_carries_the_status_and_body_of_the_reference banner 13"
    );
    eprintln!(
        "=== help::every_failure_kind_carries_the_status_and_body_of_the_reference banner 14"
    );
    let fixture = load("errors");
    let cases = fixture["cases"].as_array().expect("a list of cases");
    assert!(!cases.is_empty(), "the fixtures have failure cases");
    for case in cases {
        let label = case["label"].as_str().expect("a label");
        let built = failure(&case["spec"]);

        if let Some(refusal) = case.get("refusal") {
            let refused = built.expect_err("an owed status is refused");
            assert_eq!(
                refused.to_string(),
                refusal.as_str().expect("the refusal text"),
                "{label}: the refusal differs"
            );
            continue;
        }

        let built = built.unwrap_or_else(|error| panic!("{label}: {error}"));
        assert_eq!(
            built.exit_code,
            case["exit_code"].as_i64().expect("a status") as i32,
            "{label}: the exit status differs"
        );
        if let Some(body) = case.get("body") {
            assert_eq!(
                built.body().to_string(),
                body.to_string(),
                "{label}: the JSON body differs"
            );
        }
        if let Some(nodes) = case.get("nodes") {
            assert_eq!(
                built.nodes().to_string(),
                nodes.to_string(),
                "{label}: the text nodes differ"
            );
        }
    }
}
