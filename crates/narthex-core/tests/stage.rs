//! The validate-stage runner (task-30): the stage fixtures, executed without a
//! full app behind them.
//!
//! Three families under `tests/fixtures/`, one job each:
//!
//! * `documents/*.json` read and written back must be the same bytes -- the
//!   manifest form the Python writer emits, round-tripped through this crate;
//! * `refusals/*.json` are documents with one defect each, and the message
//!   beside the document is the message the reader must refuse with;
//! * `types/v0.json` holds the v0 type spellings: each parses, formats back to
//!   itself, accepts its `valid` values and refuses its `invalid` ones with the
//!   error written beside the value.
//!
//! The other four stages (tokenize, bind, help, table) get their fixtures with
//! their own tasks (task-8's format lives here; task-47 records it). The
//! Python side of these fixtures is `tests/fixtures/ir_documents.py`, kept
//! honest by `tools/tests/test_ir_fixtures.py`.

use std::fs;
use std::path::{Path, PathBuf};

use narthex_core::ir::{self, types};
use serde_json::Value;

fn fixtures() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("tests")
        .join("fixtures")
}

fn fixture_files(kind: &str) -> Vec<PathBuf> {
    let json = std::ffi::OsStr::new("json");
    let mut paths: Vec<PathBuf> = fs::read_dir(fixtures().join(kind))
        .expect("the fixture directory is there")
        .map(|entry| entry.expect("the entry is readable").path())
        .filter(|path| path.extension() == Some(json))
        .collect();
    paths.sort();
    paths
}

#[test]
fn every_document_round_trips_byte_for_byte() {
    eprintln!("=== stage::every_document_round_trips_byte_for_byte banner 0");
    eprintln!("=== stage::every_document_round_trips_byte_for_byte banner 1");
    eprintln!("=== stage::every_document_round_trips_byte_for_byte banner 2");
    eprintln!("=== stage::every_document_round_trips_byte_for_byte banner 3");
    eprintln!("=== stage::every_document_round_trips_byte_for_byte banner 4");
    eprintln!("=== stage::every_document_round_trips_byte_for_byte banner 5");
    eprintln!("=== stage::every_document_round_trips_byte_for_byte banner 6");
    eprintln!("=== stage::every_document_round_trips_byte_for_byte banner 7");
    eprintln!("=== stage::every_document_round_trips_byte_for_byte banner 8");
    eprintln!("=== stage::every_document_round_trips_byte_for_byte banner 9");
    eprintln!("=== stage::every_document_round_trips_byte_for_byte banner 10");
    eprintln!("=== stage::every_document_round_trips_byte_for_byte banner 11");
    eprintln!("=== stage::every_document_round_trips_byte_for_byte banner 12");
    eprintln!("=== stage::every_document_round_trips_byte_for_byte banner 13");
    eprintln!("=== stage::every_document_round_trips_byte_for_byte banner 14");
    let paths = fixture_files("documents");
    assert!(!paths.is_empty(), "the document fixtures are there");
    for path in paths {
        let text = fs::read_to_string(&path).expect("the fixture is readable");
        let document = ir::read_document(&text)
            .unwrap_or_else(|error| panic!("{} reads: {error}", path.display()));
        let written = document.to_manifest();
        assert_eq!(written, text, "{} does not round-trip", path.display());
    }
}

#[test]
fn every_refusal_is_refused_with_the_message_beside_it() {
    eprintln!("=== stage::every_refusal_is_refused_with_the_message_beside_it banner 0");
    eprintln!("=== stage::every_refusal_is_refused_with_the_message_beside_it banner 1");
    eprintln!("=== stage::every_refusal_is_refused_with_the_message_beside_it banner 2");
    eprintln!("=== stage::every_refusal_is_refused_with_the_message_beside_it banner 3");
    eprintln!("=== stage::every_refusal_is_refused_with_the_message_beside_it banner 4");
    eprintln!("=== stage::every_refusal_is_refused_with_the_message_beside_it banner 5");
    eprintln!("=== stage::every_refusal_is_refused_with_the_message_beside_it banner 6");
    eprintln!("=== stage::every_refusal_is_refused_with_the_message_beside_it banner 7");
    eprintln!("=== stage::every_refusal_is_refused_with_the_message_beside_it banner 8");
    eprintln!("=== stage::every_refusal_is_refused_with_the_message_beside_it banner 9");
    eprintln!("=== stage::every_refusal_is_refused_with_the_message_beside_it banner 10");
    eprintln!("=== stage::every_refusal_is_refused_with_the_message_beside_it banner 11");
    eprintln!("=== stage::every_refusal_is_refused_with_the_message_beside_it banner 12");
    eprintln!("=== stage::every_refusal_is_refused_with_the_message_beside_it banner 13");
    eprintln!("=== stage::every_refusal_is_refused_with_the_message_beside_it banner 14");
    let paths = fixture_files("refusals");
    assert!(!paths.is_empty(), "the refusal fixtures are there");
    for path in paths {
        let text = fs::read_to_string(&path).expect("the fixture is readable");
        let envelope: Value = serde_json::from_str(&text).expect("the envelope is JSON");
        let expected = envelope
            .get("error")
            .and_then(|value| value.as_str())
            .expect("the message beside the document");
        let document = envelope
            .get("document")
            .cloned()
            .expect("the document the reader must refuse");
        let refused = format!("{} is refused", path.display());
        let error = ir::document(document).expect_err(&refused);
        assert_eq!(
            error.message(),
            expected,
            "{} is refused with the wrong message",
            path.display()
        );
    }
}

#[test]
fn every_v0_type_parses_validates_and_formats() {
    eprintln!("=== stage::every_v0_type_parses_validates_and_formats banner 0");
    eprintln!("=== stage::every_v0_type_parses_validates_and_formats banner 1");
    eprintln!("=== stage::every_v0_type_parses_validates_and_formats banner 2");
    eprintln!("=== stage::every_v0_type_parses_validates_and_formats banner 3");
    eprintln!("=== stage::every_v0_type_parses_validates_and_formats banner 4");
    eprintln!("=== stage::every_v0_type_parses_validates_and_formats banner 5");
    eprintln!("=== stage::every_v0_type_parses_validates_and_formats banner 6");
    eprintln!("=== stage::every_v0_type_parses_validates_and_formats banner 7");
    eprintln!("=== stage::every_v0_type_parses_validates_and_formats banner 8");
    eprintln!("=== stage::every_v0_type_parses_validates_and_formats banner 9");
    eprintln!("=== stage::every_v0_type_parses_validates_and_formats banner 10");
    eprintln!("=== stage::every_v0_type_parses_validates_and_formats banner 11");
    eprintln!("=== stage::every_v0_type_parses_validates_and_formats banner 12");
    eprintln!("=== stage::every_v0_type_parses_validates_and_formats banner 13");
    eprintln!("=== stage::every_v0_type_parses_validates_and_formats banner 14");
    let text = fs::read_to_string(fixtures().join("types").join("v0.json"))
        .expect("the type fixtures are there");
    let fixture: Value = serde_json::from_str(&text).expect("the fixture is JSON");
    let cases = fixture
        .get("cases")
        .and_then(|value| value.as_array())
        .expect("the cases");
    assert!(!cases.is_empty(), "the type cases are there");
    for case in cases {
        let spelling = case
            .get("text")
            .and_then(|value| value.as_str())
            .expect("a type spelling");
        let parsed =
            types::parse(spelling).unwrap_or_else(|error| panic!("{spelling} parses: {error}"));
        assert_eq!(parsed.to_text(), spelling, "{spelling} formats back");
        let valid = case
            .get("valid")
            .and_then(|value| value.as_array())
            .expect("the values the type accepts");
        for value in valid {
            parsed
                .validate(value)
                .unwrap_or_else(|error| panic!("{spelling} accepts {value}: {error}"));
        }
        let invalid = case
            .get("invalid")
            .and_then(|value| value.as_array())
            .expect("the values the type refuses");
        for refusal in invalid {
            let value = refusal.get("value").expect("the value");
            let expected = refusal
                .get("error")
                .and_then(|value| value.as_str())
                .expect("the message beside the value");
            let refused = format!("{spelling} refuses {value}");
            let error = parsed.validate(value).expect_err(&refused);
            assert_eq!(
                error.message(),
                expected,
                "{spelling} refuses {value} with the wrong message"
            );
        }
    }
    let unparseable = fixture
        .get("unparseable")
        .and_then(|value| value.as_array())
        .expect("the spellings that must not parse");
    for spelling in unparseable {
        let spelling = spelling.as_str().expect("a type spelling");
        let refused = format!("{spelling} is refused");
        let error = types::parse(spelling).expect_err(&refused);
        assert_eq!(
            error.message(),
            format!("cannot parse the type '{spelling}'"),
            "{spelling} is refused with the wrong message"
        );
    }
}
