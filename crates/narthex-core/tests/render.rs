//! The render fixtures (task-33): the reference's bytes, judged against
//! Rust.
//!
//! Two families under `tests/fixtures/`:
//!
//! * `render/cases.json` -- one case per shape the renderers see: a value
//!   beside its JSON document, its records view and its plain view, plus
//!   the block methods (table, tree, rule, panel, columns, padding, align,
//!   syntax, markdown, style, help) with the bytes each answers;
//! * `format/cases.json` -- the canonical formatters of decision-10: floats
//!   as text and as JSON, moments, durations, and display width against the
//!   shared fixture.
//!
//! The expectations are the Python reference's answers (see
//! `tests/fixtures/render_fixtures.py`), so this runner judges Rust against
//! Python, not against a re-reading of the rules. The freshness test is
//! `tools/tests/test_render_fixtures.py`.

use std::fs;
use std::path::Path;

use narthex_core::render::format;
use narthex_core::render::json;
use narthex_core::render::plain::Plain;
use narthex_core::render::tsv;
use narthex_core::render::value::Cell;
use serde_json::Value;

/// The width the reference's fixtures lay every block out at.
const WIDTH: usize = 40;

fn fixtures() -> std::path::PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("tests")
        .join("fixtures")
}

fn load(kind: &str) -> Vec<Value> {
    let path = fixtures().join(kind).join("cases.json");
    let text = fs::read_to_string(&path).expect("the fixture is readable");
    let document: Value = serde_json::from_str(&text).expect("the fixture is JSON");
    document["cases"]
        .as_array()
        .expect("cases is an array")
        .clone()
}

/// One value as the JSON document the case pins, or the refusal it pins
/// beside the message and the hint.
fn assert_json(value: &Cell, case: &Value, label: &str) {
    if let Some(expected) = case["json"].as_str() {
        let line = json::json_line(value).unwrap_or_else(|error| {
            let message = error.message;
            panic!("{label} encodes: {message}")
        });
        assert_eq!(line, expected, "json {label}");
        return;
    }
    let expected = case["json_error"]
        .as_object()
        .unwrap_or_else(|| panic!("{label} pins an error"));
    let error = json::json_line(value)
        .err()
        .unwrap_or_else(|| panic!("{label} is refused"));
    assert_eq!(
        error.message,
        expected
            .get("message")
            .and_then(Value::as_str)
            .expect("a message"),
        "message {label}"
    );
    assert_eq!(
        error.hint.as_deref(),
        expected.get("hint").and_then(Value::as_str),
        "hint {label}"
    );
}

#[test]
fn every_value_is_the_reference_bytes() {
    eprintln!("=== render::every_value_is_the_reference_bytes banner 0");
    eprintln!("=== render::every_value_is_the_reference_bytes banner 1");
    eprintln!("=== render::every_value_is_the_reference_bytes banner 2");
    eprintln!("=== render::every_value_is_the_reference_bytes banner 3");
    eprintln!("=== render::every_value_is_the_reference_bytes banner 4");
    eprintln!("=== render::every_value_is_the_reference_bytes banner 5");
    eprintln!("=== render::every_value_is_the_reference_bytes banner 6");
    eprintln!("=== render::every_value_is_the_reference_bytes banner 7");
    eprintln!("=== render::every_value_is_the_reference_bytes banner 8");
    eprintln!("=== render::every_value_is_the_reference_bytes banner 9");
    eprintln!("=== render::every_value_is_the_reference_bytes banner 10");
    eprintln!("=== render::every_value_is_the_reference_bytes banner 11");
    eprintln!("=== render::every_value_is_the_reference_bytes banner 12");
    eprintln!("=== render::every_value_is_the_reference_bytes banner 13");
    eprintln!("=== render::every_value_is_the_reference_bytes banner 14");
    for case in load("render") {
        if case.get("kind").is_some() {
            continue;
        }
        let label = case["label"].as_str().expect("a label");
        let value = Cell::decode(&case["value"]);
        assert_json(&value, &case, label);
        let expected_tsv = case["tsv"].as_str();
        let records = tsv::records(&value, true, None);
        assert_eq!(records.as_deref(), expected_tsv, "tsv {label}");
        let plain = Plain { width: WIDTH };
        assert_eq!(
            plain.view(&value),
            case["view"].as_str().expect("a view"),
            "view {label}"
        );
    }
}

#[test]
fn every_block_is_the_reference_bytes() {
    eprintln!("=== render::every_block_is_the_reference_bytes banner 0");
    eprintln!("=== render::every_block_is_the_reference_bytes banner 1");
    eprintln!("=== render::every_block_is_the_reference_bytes banner 2");
    eprintln!("=== render::every_block_is_the_reference_bytes banner 3");
    eprintln!("=== render::every_block_is_the_reference_bytes banner 4");
    eprintln!("=== render::every_block_is_the_reference_bytes banner 5");
    eprintln!("=== render::every_block_is_the_reference_bytes banner 6");
    eprintln!("=== render::every_block_is_the_reference_bytes banner 7");
    eprintln!("=== render::every_block_is_the_reference_bytes banner 8");
    eprintln!("=== render::every_block_is_the_reference_bytes banner 9");
    eprintln!("=== render::every_block_is_the_reference_bytes banner 10");
    eprintln!("=== render::every_block_is_the_reference_bytes banner 11");
    eprintln!("=== render::every_block_is_the_reference_bytes banner 12");
    eprintln!("=== render::every_block_is_the_reference_bytes banner 13");
    eprintln!("=== render::every_block_is_the_reference_bytes banner 14");
    for case in load("render") {
        let Some(kind) = case.get("kind").and_then(Value::as_str) else {
            continue;
        };
        let label = case["label"].as_str().expect("a label");
        let plain = Plain {
            width: case
                .get("width")
                .and_then(Value::as_u64)
                .map(|width| width as usize)
                .unwrap_or(WIDTH),
        };
        let text = match kind {
            "table" => {
                let columns: Vec<&str> = case["columns"]
                    .as_array()
                    .expect("columns")
                    .iter()
                    .map(|name| name.as_str().expect("a column"))
                    .collect();
                let rows: Vec<Vec<Cell>> = case["rows"]
                    .as_array()
                    .expect("rows")
                    .iter()
                    .map(|row| {
                        row.as_array()
                            .expect("a row")
                            .iter()
                            .map(Cell::decode)
                            .collect()
                    })
                    .collect();
                plain.table(
                    &columns,
                    &rows,
                    case.get("title").and_then(Value::as_str),
                    case.get("caption").and_then(Value::as_str),
                )
            }
            "tree" => plain.tree(&Cell::decode(&case["value"])),
            "rule" => plain.rule(case.get("title").and_then(Value::as_str).unwrap_or("")),
            "panel" => plain.panel(
                case["text"].as_str().expect("text"),
                case.get("title").and_then(Value::as_str),
            ),
            "columns" => {
                let items: Vec<String> = case["items"]
                    .as_array()
                    .expect("items")
                    .iter()
                    .map(|item| item.as_str().expect("an item").to_string())
                    .collect();
                plain.columns(&items)
            }
            "padding" => plain.padding(
                case["text"].as_str().expect("text"),
                case["size"].as_u64().expect("size") as usize,
            ),
            "align" => plain.align(
                case["text"].as_str().expect("text"),
                case["where"].as_str().expect("where"),
                case.get("width")
                    .and_then(Value::as_u64)
                    .map(|w| w as usize),
            ),
            "syntax" => plain.syntax(
                case["code"].as_str().expect("code"),
                case["line_numbers"].as_bool().expect("line_numbers"),
            ),
            "markdown" => plain.markdown(case["text"].as_str().expect("text")),
            "style" => plain.style(case["text"].as_str().expect("text")),
            "help" => plain.help(case["text"].as_str().expect("text")),
            other => panic!("{label}: no renderer named {other}"),
        };
        assert_eq!(
            text,
            case["expected"].as_str().expect("expected"),
            "{kind} {label}"
        );
    }
}

/// One format input as the float it names: a JSON number, or the tag for
/// the three JSON has none of.
fn decode_float(input: &Value) -> f64 {
    if let Some(number) = input.as_f64() {
        return number;
    }
    match input["$float"].as_str() {
        Some("nan") => f64::NAN,
        Some("inf") => f64::INFINITY,
        Some("-inf") => f64::NEG_INFINITY,
        other => panic!("no float named {other:?}"),
    }
}

#[test]
fn every_canonical_format_is_the_reference_bytes() {
    eprintln!("=== render::every_canonical_format_is_the_reference_bytes banner 0");
    eprintln!("=== render::every_canonical_format_is_the_reference_bytes banner 1");
    eprintln!("=== render::every_canonical_format_is_the_reference_bytes banner 2");
    eprintln!("=== render::every_canonical_format_is_the_reference_bytes banner 3");
    eprintln!("=== render::every_canonical_format_is_the_reference_bytes banner 4");
    eprintln!("=== render::every_canonical_format_is_the_reference_bytes banner 5");
    eprintln!("=== render::every_canonical_format_is_the_reference_bytes banner 6");
    eprintln!("=== render::every_canonical_format_is_the_reference_bytes banner 7");
    eprintln!("=== render::every_canonical_format_is_the_reference_bytes banner 8");
    eprintln!("=== render::every_canonical_format_is_the_reference_bytes banner 9");
    eprintln!("=== render::every_canonical_format_is_the_reference_bytes banner 10");
    eprintln!("=== render::every_canonical_format_is_the_reference_bytes banner 11");
    eprintln!("=== render::every_canonical_format_is_the_reference_bytes banner 12");
    eprintln!("=== render::every_canonical_format_is_the_reference_bytes banner 13");
    eprintln!("=== render::every_canonical_format_is_the_reference_bytes banner 14");
    for case in load("format") {
        let kind = case["kind"].as_str().expect("a kind");
        let label = format!("{kind} {}", case["input"]);
        match kind {
            "float_text" => {
                assert_eq!(
                    format::float_text(decode_float(&case["input"])),
                    case["expected"].as_str().expect("expected"),
                    "{label}"
                );
            }
            "float_json" => match format::float_json(decode_float(&case["input"])) {
                Ok(text) => assert_eq!(
                    text,
                    case["expected"].as_str().expect("expected"),
                    "{label}"
                ),
                Err(message) => {
                    let expected = case["error"]
                        .as_object()
                        .unwrap_or_else(|| panic!("{label} pins an error"));
                    assert_eq!(
                        message,
                        expected
                            .get("message")
                            .and_then(Value::as_str)
                            .expect("a message"),
                        "{label}"
                    );
                }
            },
            "moment_text" => {
                let raw = case["input"]["$moment"].as_str().expect("a moment");
                assert_eq!(
                    format::moment_text(raw),
                    case["expected"].as_str().expect("expected"),
                    "{label}"
                );
            }
            "moment_json" => {
                let raw = case["input"]["$moment"].as_str().expect("a moment");
                let text = serde_json::to_string(&format::moment_text(raw))
                    .expect("a string is encodable");
                assert_eq!(
                    text,
                    case["expected"].as_str().expect("expected"),
                    "{label}"
                );
            }
            "duration_text" => {
                let ns = case["input"]["$duration"].as_i64().expect("nanoseconds");
                assert_eq!(
                    format::duration_text(ns),
                    case["expected"].as_str().expect("expected"),
                    "{label}"
                );
            }
            "duration_json" => {
                let ns = case["input"]["$duration"].as_i64().expect("nanoseconds");
                let text = serde_json::to_string(&format::duration_text(ns))
                    .expect("a string is encodable");
                assert_eq!(
                    text,
                    case["expected"].as_str().expect("expected"),
                    "{label}"
                );
            }
            "width" => {
                let text = case["input"].as_str().expect("text");
                assert_eq!(
                    format::display_width(text),
                    case["expected"].as_u64().expect("a width") as usize,
                    "{label}"
                );
            }
            other => panic!("no formatter named {other}"),
        }
    }
}
