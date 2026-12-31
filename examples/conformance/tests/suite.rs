//! The runner's own tests: the suite passes, and the runner would notice if it
//! did not.
//!
//! The second half matters more than the first. A runner that answers "all
//! identical" whatever it is handed passes this suite and every other, so the
//! tests change a recorded answer and watch it be caught.

use std::path::PathBuf;

use conformance::run;
use conformance::runner::run_case;
use narthex::serde_json::{Value, from_str, json, to_string};

/// The suite both apps answer to, as the crate names it.
fn suite_path() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("../../crates/narthex-core/tests/fixtures/pipeline/cases.json")
}

/// The suite's text: the file this crate is built to run.
fn suite() -> String {
    std::fs::read_to_string(suite_path()).expect("the suite is where the crate says it is")
}

/// The first case, for focused malformed-input tests.
fn first_case_mut(suite: &mut Value) -> &mut Value {
    suite
        .get_mut("cases")
        .and_then(Value::as_array_mut)
        .and_then(|cases| cases.first_mut())
        .expect("the suite has a first case")
}

/// Change one field of the first case and serialize the resulting suite.
fn changed_suite(change: impl FnOnce(&mut Value)) -> String {
    let mut suite: Value = from_str(&suite()).expect("the suite parses");
    change(first_case_mut(&mut suite));
    to_string(&suite).expect("the suite serialises")
}

/// Replace a field without relying on `Value` indexing implementation details.
fn set_field(case: &mut Value, key: &str, value: Value) {
    *case.get_mut(key).expect("the field exists") = value;
}

#[test]
fn the_unmodified_suite_passes() {
    let verdicts = run(&suite()).expect("the suite parses");
    assert_eq!(verdicts.len(), 22, "the suite carries twenty-two cases");
    let differing: Vec<String> = verdicts
        .iter()
        .filter(|verdict| !verdict.identical())
        .map(|verdict| format!("{}: {}", verdict.name, verdict.differing.join(", ")))
        .collect();
    assert!(
        differing.is_empty(),
        "the suite does not pass:\n{}",
        differing.join("\n")
    );
}

#[test]
fn a_recorded_answer_that_changes_is_caught() {
    let mut suite: Value = from_str(&suite()).expect("the suite parses");
    let case = first_case_mut(&mut suite);
    let name = case
        .get("name")
        .and_then(Value::as_str)
        .expect("a case has a name")
        .to_string();
    let expected = case
        .get_mut("expected")
        .and_then(Value::as_object_mut)
        .expect("a case carries its expected answer");
    expected.insert(
        "stdout".to_string(),
        Value::from("the suite says something else\n"),
    );

    let text = to_string(&suite).expect("the suite serialises");
    let verdicts = run(&text).expect("the suite parses");
    let changed = verdicts
        .iter()
        .find(|verdict| verdict.name == name)
        .expect("the changed case is still in the suite");
    assert!(
        changed.differing.iter().any(|channel| channel == "stdout"),
        "{name} answered something the suite does not record, and the runner said {:?}",
        changed.differing
    );
}

#[test]
fn a_file_that_is_not_a_suite_is_refused() {
    assert!(run("not json").is_err());
    assert!(run("{}").is_err());
    assert!(run("[]").is_err());
    assert!(run("{\"cases\": 1}").is_err());
}

#[test]
fn an_empty_suite_is_refused() {
    assert!(run("{\"cases\":[]}").is_err());
}

#[test]
fn malformed_case_fields_are_refused() {
    assert!(
        run(&changed_suite(|case| {
            case.as_object_mut()
                .expect("a case is an object")
                .remove("name");
        }))
        .is_err()
    );
    assert!(run(&changed_suite(|case| set_field(case, "argv", json!([1])))).is_err());
    assert!(run(&changed_suite(|case| set_field(case, "argv", json!("go")))).is_err());
    assert!(
        run(&changed_suite(|case| set_field(
            case,
            "env",
            json!({"DEMO_MODE": 1})
        )))
        .is_err()
    );
    assert!(run(&changed_suite(|case| set_field(case, "env", json!([])))).is_err());
    assert!(
        run(&changed_suite(|case| {
            set_field(
                case,
                "host",
                json!({"answers": [{"value": "missing label"}]}),
            );
        }))
        .is_err()
    );
    assert!(
        run(&changed_suite(|case| set_field(
            case,
            "host",
            json!({"tty": "yes"})
        )))
        .is_err()
    );
    assert!(
        run(&changed_suite(|case| set_field(
            case,
            "host",
            json!({"width": -1})
        )))
        .is_err()
    );
}

#[test]
fn an_unknown_application_is_refused() {
    let text = changed_suite(|case| set_field(case, "name", Value::from("not-declared")));
    let error = run(&text).expect_err("unknown applications are not run");
    assert!(error.contains("no reference app declares"), "{error}");

    let suite: Value = from_str(&text).expect("the suite parses");
    let parity_error = run_case(&suite["cases"][0]).expect_err("parity rejects the same case");
    assert!(
        parity_error.contains("no reference app declares"),
        "{parity_error}"
    );
}

#[test]
fn parity_keeps_the_document_as_an_additional_channel() {
    let suite: Value = from_str(&suite()).expect("the suite parses");
    let case = &suite["cases"][0];
    let outcome = run_case(case).expect("the case runs").into_value();
    for channel in [
        "exit_code",
        "records",
        "stdout",
        "stderr",
        "trace",
        "document",
    ] {
        assert!(outcome.get(channel).is_some(), "missing {channel}");
    }
}
