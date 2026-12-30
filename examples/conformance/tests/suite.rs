//! The runner's own tests: the suite passes, and the runner would notice if it
//! did not.
//!
//! The second half matters more than the first. A runner that answers "all
//! identical" whatever it is handed passes this suite and every other, so the
//! tests change a recorded answer and watch it be caught.

use std::path::PathBuf;

use conformance::run;
use narthex::serde_json::{Value, from_str, to_string};

/// The suite both apps answer to, as the crate names it.
fn suite_path() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("../../crates/narthex-core/tests/fixtures/pipeline/cases.json")
}

/// The suite's text: the file this crate is built to run.
fn suite() -> String {
    std::fs::read_to_string(suite_path()).expect("the suite is where the crate says it is")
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
    let case = suite
        .get_mut("cases")
        .and_then(Value::as_array_mut)
        .and_then(|cases| cases.first_mut())
        .expect("the suite has a first case");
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
    assert!(run("{\"cases\": 1}").is_err());
}
