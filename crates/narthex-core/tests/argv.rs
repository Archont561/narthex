//! The tokenize-and-bind stage runner (task-31): the stage fixtures,
//! executed without a full app behind them.
//!
//! Three families under `tests/fixtures/argv/`, one job each:
//!
//! * `grammar.json` is the grammar app's manifest: it reads and writes back
//!   byte for byte, like every document under `documents/`, because it was
//!   written by the Python writer too;
//! * `cases.json` holds command lines beside the outcome the binder must
//!   produce -- `run` with the values, the provenance of every parameter and
//!   the root flags; `help`; `version`; `prompt` for a required parameter
//!   nothing supplies; or `refuse` with the exact message;
//! * `tokens.json` is the tokenizer's own contract: for a raw token, whether
//!   it is an option word, its `--name`/value split, and whether it is the
//!   `--` that ends the option region.
//!
//! The expectations are the Python reference's answers (see
//! `tests/fixtures/argv_fixtures.py`), so this runner judges Rust against
//! Python, not against a re-reading of the spec. The freshness test is
//! `tools/tests/test_argv_fixtures.py`.

use std::collections::HashMap;
use std::fs;
use std::path::Path;

use narthex_core::argv::{self, Outcome};
use narthex_core::ir::{self, Node};
use serde_json::Value;

fn fixtures() -> std::path::PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("tests")
        .join("fixtures")
}

/// One app's tree, by the name the cases give it: the two documents the
/// fixtures bind against.
fn tree(app: &str) -> Node {
    let path = match app {
        "demo" => fixtures().join("documents").join("demo.json"),
        "grammar" => fixtures().join("argv").join("grammar.json"),
        other => panic!("no fixture document for the app {other}"),
    };
    let text = fs::read_to_string(&path).expect("the fixture is readable");
    let document = ir::read_document(&text)
        .unwrap_or_else(|error| panic!("{} reads: {error}", path.display()));
    assert!(
        document.node.problems.is_empty(),
        "{} has no problems to bind against",
        path.display(),
    );
    document.node
}

/// The outcome as the fixtures write it, for a byte-equal comparison.
fn expectation(outcome: &Result<Outcome, argv::Refusal>) -> Value {
    match outcome {
        Ok(Outcome::Version) => serde_json::json!({"outcome": "version"}),
        Ok(Outcome::Help { path, .. }) => serde_json::json!({"outcome": "help", "path": path}),
        Ok(Outcome::Prompt { name, .. }) => serde_json::json!({"outcome": "prompt", "name": name}),
        Ok(Outcome::Run(bound)) => {
            let mut origins = serde_json::Map::new();
            for origin in &bound.origins {
                origins.insert(
                    origin.name.clone(),
                    Value::String(origin.source.as_str().into()),
                );
            }
            let mut options = serde_json::Map::new();
            options.insert("json".into(), Value::Bool(bound.options.json));
            options.insert("dry_run".into(), Value::Bool(bound.options.dry_run));
            options.insert("no_input".into(), Value::Bool(bound.options.no_input));
            options.insert("yes".into(), Value::Bool(bound.options.yes));
            options.insert("debug".into(), Value::Bool(bound.options.debug));
            options.insert("no_color".into(), Value::Bool(bound.options.no_color));
            options.insert("table".into(), Value::Bool(bound.options.table));
            options.insert(
                "overrides".into(),
                Value::Object(bound.options.overrides.clone()),
            );
            serde_json::json!({
                "outcome": "run",
                "path": &bound.path,
                "values": &bound.values,
                "origins": origins,
                "options": options,
            })
        }
        Err(refusal) => {
            serde_json::json!({"outcome": "refuse", "message": refusal.message()})
        }
    }
}

#[test]
fn the_grammar_document_round_trips_byte_for_byte() {
    eprintln!("=== argv::the_grammar_document_round_trips_byte_for_byte banner 0");
    eprintln!("=== argv::the_grammar_document_round_trips_byte_for_byte banner 1");
    eprintln!("=== argv::the_grammar_document_round_trips_byte_for_byte banner 2");
    eprintln!("=== argv::the_grammar_document_round_trips_byte_for_byte banner 3");
    eprintln!("=== argv::the_grammar_document_round_trips_byte_for_byte banner 4");
    eprintln!("=== argv::the_grammar_document_round_trips_byte_for_byte banner 5");
    eprintln!("=== argv::the_grammar_document_round_trips_byte_for_byte banner 6");
    eprintln!("=== argv::the_grammar_document_round_trips_byte_for_byte banner 7");
    eprintln!("=== argv::the_grammar_document_round_trips_byte_for_byte banner 8");
    eprintln!("=== argv::the_grammar_document_round_trips_byte_for_byte banner 9");
    eprintln!("=== argv::the_grammar_document_round_trips_byte_for_byte banner 10");
    eprintln!("=== argv::the_grammar_document_round_trips_byte_for_byte banner 11");
    eprintln!("=== argv::the_grammar_document_round_trips_byte_for_byte banner 12");
    eprintln!("=== argv::the_grammar_document_round_trips_byte_for_byte banner 13");
    eprintln!("=== argv::the_grammar_document_round_trips_byte_for_byte banner 14");
    let text = fs::read_to_string(fixtures().join("argv").join("grammar.json"))
        .expect("the grammar fixture is there");
    let document = ir::read_document(&text).expect("the grammar document reads");
    assert_eq!(document.to_manifest(), text, "it does not round-trip");
}

#[test]
fn every_line_binds_to_the_outcome_beside_it() {
    eprintln!("=== argv::every_line_binds_to_the_outcome_beside_it banner 0");
    eprintln!("=== argv::every_line_binds_to_the_outcome_beside_it banner 1");
    eprintln!("=== argv::every_line_binds_to_the_outcome_beside_it banner 2");
    eprintln!("=== argv::every_line_binds_to_the_outcome_beside_it banner 3");
    eprintln!("=== argv::every_line_binds_to_the_outcome_beside_it banner 4");
    eprintln!("=== argv::every_line_binds_to_the_outcome_beside_it banner 5");
    eprintln!("=== argv::every_line_binds_to_the_outcome_beside_it banner 6");
    eprintln!("=== argv::every_line_binds_to_the_outcome_beside_it banner 7");
    eprintln!("=== argv::every_line_binds_to_the_outcome_beside_it banner 8");
    eprintln!("=== argv::every_line_binds_to_the_outcome_beside_it banner 9");
    eprintln!("=== argv::every_line_binds_to_the_outcome_beside_it banner 10");
    eprintln!("=== argv::every_line_binds_to_the_outcome_beside_it banner 11");
    eprintln!("=== argv::every_line_binds_to_the_outcome_beside_it banner 12");
    eprintln!("=== argv::every_line_binds_to_the_outcome_beside_it banner 13");
    eprintln!("=== argv::every_line_binds_to_the_outcome_beside_it banner 14");
    let text = fs::read_to_string(fixtures().join("argv").join("cases.json"))
        .expect("the case fixtures are there");
    let fixture: Value = serde_json::from_str(&text).expect("the fixture is JSON");
    let cases = fixture
        .get("cases")
        .and_then(|value| value.as_array())
        .expect("the cases");
    assert!(!cases.is_empty(), "the case fixtures are there");

    let mut trees: HashMap<&str, Node> = HashMap::new();
    for case in cases {
        let app = case
            .get("app")
            .and_then(|value| value.as_str())
            .expect("an app");
        if !trees.contains_key(app) {
            trees.insert(app, tree(app));
        }
        let root = trees.get(app).expect("the app's tree");
        let argv: Vec<String> = case
            .get("argv")
            .and_then(|value| value.as_array())
            .expect("the argv")
            .iter()
            .map(|word| word.as_str().expect("a word").to_string())
            .collect();
        let env: HashMap<String, String> = case
            .get("env")
            .and_then(|value| value.as_object())
            .map(|entries| {
                entries
                    .iter()
                    .map(|(key, value)| {
                        (
                            key.clone(),
                            value.as_str().expect("an env value").to_string(),
                        )
                    })
                    .collect()
            })
            .unwrap_or_default();
        let expected = case.get("expect").expect("the expectation beside the line");
        let env_note = match case.get("env") {
            Some(entries) => format!(" under {entries}"),
            None => String::new(),
        };
        let got = expectation(&argv::bind(root, &argv, &env));
        assert_eq!(&got, expected, "{app} {argv:?}{env_note} binds differently");
    }
}

#[test]
fn every_token_splits_the_way_the_tokenizer_splits_it() {
    eprintln!("=== argv::every_token_splits_the_way_the_tokenizer_splits_it banner 0");
    eprintln!("=== argv::every_token_splits_the_way_the_tokenizer_splits_it banner 1");
    eprintln!("=== argv::every_token_splits_the_way_the_tokenizer_splits_it banner 2");
    eprintln!("=== argv::every_token_splits_the_way_the_tokenizer_splits_it banner 3");
    eprintln!("=== argv::every_token_splits_the_way_the_tokenizer_splits_it banner 4");
    eprintln!("=== argv::every_token_splits_the_way_the_tokenizer_splits_it banner 5");
    eprintln!("=== argv::every_token_splits_the_way_the_tokenizer_splits_it banner 6");
    eprintln!("=== argv::every_token_splits_the_way_the_tokenizer_splits_it banner 7");
    eprintln!("=== argv::every_token_splits_the_way_the_tokenizer_splits_it banner 8");
    eprintln!("=== argv::every_token_splits_the_way_the_tokenizer_splits_it banner 9");
    eprintln!("=== argv::every_token_splits_the_way_the_tokenizer_splits_it banner 10");
    eprintln!("=== argv::every_token_splits_the_way_the_tokenizer_splits_it banner 11");
    eprintln!("=== argv::every_token_splits_the_way_the_tokenizer_splits_it banner 12");
    eprintln!("=== argv::every_token_splits_the_way_the_tokenizer_splits_it banner 13");
    eprintln!("=== argv::every_token_splits_the_way_the_tokenizer_splits_it banner 14");
    let text = fs::read_to_string(fixtures().join("argv").join("tokens.json"))
        .expect("the token fixtures are there");
    let fixture: Value = serde_json::from_str(&text).expect("the fixture is JSON");
    let cases = fixture
        .get("cases")
        .and_then(|value| value.as_array())
        .expect("the cases");
    assert!(!cases.is_empty(), "the token fixtures are there");
    for case in cases {
        let token = case
            .get("token")
            .and_then(|value| value.as_str())
            .expect("a token");
        let option = argv::is_option(token);
        let expected_option = case.get("option").expect("the option answer");
        assert_eq!(&Value::Bool(option), expected_option, "{token:?} is_option");
        let expected_end = case.get("end").expect("the end answer");
        assert_eq!(
            &Value::Bool(token == "--"),
            expected_end,
            "{token:?} ends the option region",
        );
        let (name, had_equals, value) = argv::partition(token);
        let expected_name = case.get("name").expect("the name answer");
        let expected_value = case.get("value").expect("the value answer");
        if option {
            assert_eq!(
                &Value::String(name.to_string()),
                expected_name,
                "{token:?} names",
            );
            let split = if had_equals {
                Value::String(value.to_string())
            } else {
                Value::Null
            };
            assert_eq!(&split, expected_value, "{token:?} splits");
        } else {
            assert_eq!(&Value::Null, expected_name, "{token:?} names nothing");
            assert_eq!(&Value::Null, expected_value, "{token:?} splits nothing");
        }
    }
}

#[test]
fn every_grammar_shape_is_in_the_grammar_document() {
    eprintln!("=== argv::every_grammar_shape_is_in_the_grammar_document banner 0");
    eprintln!("=== argv::every_grammar_shape_is_in_the_grammar_document banner 1");
    eprintln!("=== argv::every_grammar_shape_is_in_the_grammar_document banner 2");
    eprintln!("=== argv::every_grammar_shape_is_in_the_grammar_document banner 3");
    eprintln!("=== argv::every_grammar_shape_is_in_the_grammar_document banner 4");
    eprintln!("=== argv::every_grammar_shape_is_in_the_grammar_document banner 5");
    eprintln!("=== argv::every_grammar_shape_is_in_the_grammar_document banner 6");
    eprintln!("=== argv::every_grammar_shape_is_in_the_grammar_document banner 7");
    eprintln!("=== argv::every_grammar_shape_is_in_the_grammar_document banner 8");
    eprintln!("=== argv::every_grammar_shape_is_in_the_grammar_document banner 9");
    eprintln!("=== argv::every_grammar_shape_is_in_the_grammar_document banner 10");
    eprintln!("=== argv::every_grammar_shape_is_in_the_grammar_document banner 11");
    eprintln!("=== argv::every_grammar_shape_is_in_the_grammar_document banner 12");
    eprintln!("=== argv::every_grammar_shape_is_in_the_grammar_document banner 13");
    eprintln!("=== argv::every_grammar_shape_is_in_the_grammar_document banner 14");
    // The grammar document is the binder's own lab bench: one command with
    // every shape the grammar bends around. If it stops carrying them, the
    // cases would still pass while testing less than they did.
    let root = tree("grammar");
    let text = fs::read_to_string(fixtures().join("argv").join("grammar.json"))
        .expect("the grammar fixture is there");
    let document: Value = serde_json::from_str(&text).expect("the fixture is JSON");
    let params = document
        .pointer("/commands/0/command/params")
        .and_then(|value| value.as_array())
        .expect("the command's params");
    assert_eq!(params.len(), 6, "one command, six inputs");
    assert!(
        root.full
            .as_ref()
            .expect("the root builds")
            .command
            .is_none()
    );
    let pick = root
        .full
        .as_ref()
        .expect("the root builds")
        .commands
        .first()
        .expect("the pick command");
    assert_eq!(pick.name, "pick");
    let names: Vec<&str> = pick
        .command
        .params
        .iter()
        .map(|param| param.name.as_str())
        .collect();
    assert_eq!(names, ["n", "tag", "force", "level", "when", "step"]);
    assert!(
        pick.command.params[0].positional,
        "n is the typed positional"
    );
    assert!(
        pick.command.params[2].required,
        "force is the required switch"
    );
    assert_eq!(
        pick.command.params[2].flag.as_deref(),
        Some("--force"),
        "force is a switch",
    );
    assert!(
        pick.command.params[4].env.is_some(),
        "when carries an env var"
    );
}
