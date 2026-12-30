//! One record as one compact JSON document: the bytes ``json_line`` writes
//! (task-33).
//!
//! The document is ``ensure_ascii=False`` with no spaces, floats in the
//! canonical text of decision-10 (so ``1e+16``, not ``1e16``), and a record's
//! fields in the order they were declared -- model field order, which
//! ``preserve_order`` keeps.

use super::format;
use super::value::Cell;

/// What the encoder refuses: the message the reference raises with, and the
/// hint it suggests beside it.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Error {
    pub message: String,
    pub hint: Option<String>,
}

/// One value as one compact JSON document, or what the reference refuses to
/// write for it.
pub fn json_line(value: &Cell) -> Result<String, Error> {
    let mut out = String::new();
    write_value(&mut out, value, "$")?;
    Ok(out)
}

fn write_value(out: &mut String, value: &Cell, path: &str) -> Result<(), Error> {
    match value {
        Cell::Null => out.push_str("null"),
        Cell::Bool(flag) => out.push_str(if *flag { "true" } else { "false" }),
        Cell::Int(int) => out.push_str(&int.to_string()),
        Cell::BigInt(text) => out.push_str(text),
        Cell::Float(real) => {
            out.push_str(&format::float_json(*real).map_err(|message| Error {
                message,
                hint: None,
            })?);
        }
        Cell::Str(text) => out.push_str(&string(text)),
        Cell::Moment(raw) => out.push_str(&string(&format::moment_text(raw))),
        Cell::Decimal(text) => out.push_str(&string(text)),
        Cell::Duration(ns) => out.push_str(&string(&format::duration_text(*ns))),
        Cell::Bytes(_) => {
            return Err(Error {
                message: format!(
                    "cannot encode bytes at {path}: no JSON codec is registered for bytes"
                ),
                hint: Some("register one with @codec.json(bytes)".to_string()),
            });
        }
        Cell::List(items) => {
            out.push('[');
            for (index, item) in items.iter().enumerate() {
                if index > 0 {
                    out.push(',');
                }
                write_value(out, item, &format!("{path}[{index}]"))?;
            }
            out.push(']');
        }
        Cell::Record(entries) => {
            out.push('{');
            for (index, (name, item)) in entries.iter().enumerate() {
                if index > 0 {
                    out.push(',');
                }
                out.push_str(&string(name));
                out.push(':');
                write_value(out, item, &format!("{path}.{name}"))?;
            }
            out.push('}');
        }
    }
    Ok(())
}

/// One string as a JSON document writes it: ``serde_json`` escapes exactly
/// what the reference does -- quotes and backslash, the short escapes, the
/// controls as lowercase ``\\u00xx`` -- and leaves the rest as it stands.
fn string(text: &str) -> String {
    serde_json::to_string(text).expect("a string is encodable")
}
