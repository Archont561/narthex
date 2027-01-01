//! The values a renderer is given: JSON with a word for what JSON has none
//! for (task-33).
//!
//! A fixture carries its input as plain JSON -- an object is a record, an
//! array a list -- with a tag for the typed leaves: ``$moment`` holds the
//! raw ISO text so this side applies the ``Z`` rule itself, ``$duration``
//! nanoseconds (Go's own representation), ``$decimal`` exact text,
//! ``$float`` the three names JSON cannot hold, ``$bytes`` octets.
//!
//! The tags are a convention on the values the framework itself writes, not
//! a guarantee about every ``$``-key an object may carry: a command that
//! returns a single-key object named ``$bytes`` or ``$float`` collides with
//! the tag, and the decode path is the boundary where host-provided JSON
//! enters. A malformed tag -- ``$bytes`` that is not an array of 0-255
//! integers, or ``$float`` with an unknown name -- is refused by degrading
//! the object to a record, the shape it had before the tag was read, rather
//! than by panicking or silently truncating it (task-86).

use serde_json::Value;

use super::format;

/// One value as the renderers see it: the JSON shapes, with the typed leaves
/// the tags name.
#[derive(Debug, Clone, PartialEq)]
pub enum Cell {
    Null,
    Bool(bool),
    Int(i64),
    /// An integer outside the signed 64-bit range, kept as its exact JSON
    /// integer text. Python integers are not limited to `i64`.
    BigInt(String),
    Float(f64),
    Str(String),
    Bytes(Vec<u8>),
    /// A moment as the tag carried it: raw ISO, offset and all.
    Moment(String),
    Decimal(String),
    /// A duration in nanoseconds: Go's representation.
    Duration(i64),
    List(Vec<Cell>),
    /// A record's fields, in the order they were declared.
    Record(Vec<(String, Cell)>),
}

impl Cell {
    /// A value as the fixtures carry it.
    pub fn decode(value: &Value) -> Cell {
        match value {
            Value::Null => Cell::Null,
            Value::Bool(flag) => Cell::Bool(*flag),
            Value::Number(number) => {
                if let Some(int) = number.as_i64() {
                    Cell::Int(int)
                } else if number.is_f64() {
                    Cell::Float(number.as_f64().unwrap_or_default())
                } else {
                    Cell::BigInt(number.to_string())
                }
            }
            Value::String(text) => Cell::Str(text.clone()),
            Value::Array(items) => Cell::List(items.iter().map(Cell::decode).collect()),
            Value::Object(map) => {
                if map.len() == 1 {
                    let (key, inner) = map.iter().next().expect("a one-entry object");
                    match key.as_str() {
                        "$moment" => {
                            if let Some(text) = inner.as_str() {
                                return Cell::Moment(text.to_string());
                            }
                        }
                        "$duration" => {
                            if let Some(ns) = inner.as_i64() {
                                return Cell::Duration(ns);
                            }
                        }
                        "$decimal" => {
                            if let Some(text) = inner.as_str() {
                                return Cell::Decimal(text.to_string());
                            }
                        }
                        "$float" => {
                            if let Some(name) = inner.as_str() {
                                // An unknown name is not one of the three JSON
                                // has no number for; degrade to a record rather
                                // than panic (task-86).
                                let value = match name {
                                    "nan" => Some(f64::NAN),
                                    "inf" => Some(f64::INFINITY),
                                    "-inf" => Some(f64::NEG_INFINITY),
                                    _ => None,
                                };
                                if let Some(value) = value {
                                    return Cell::Float(value);
                                }
                            }
                        }
                        "$bytes" => {
                            // Octets are 0-255 integers; a non-array, a
                            // non-integer element, or an out-of-range octet is
                            // not a tag value. Refuse it by degrading to a
                            // record rather than panicking or truncating the
                            // out-of-range octet with `as u8` (task-86).
                            if let Some(items) = inner.as_array() {
                                let valid = items
                                    .iter()
                                    .all(|item| item.as_u64().is_some_and(|n| n <= 255));
                                if valid {
                                    let octets = items
                                        .iter()
                                        .map(|item| item.as_u64().expect("a valid octet") as u8)
                                        .collect();
                                    return Cell::Bytes(octets);
                                }
                            }
                        }
                        _ => {}
                    }
                }
                Cell::Record(
                    map.iter()
                        .map(|(name, item)| (name.clone(), Cell::decode(item)))
                        .collect(),
                )
            }
        }
    }

    /// True for a value with a text form of its own: everything but a list
    /// or a record (Python's ``scalar``).
    pub fn is_scalar(&self) -> bool {
        !matches!(self, Cell::List(_) | Cell::Record(_))
    }

    /// The text form of a scalar, as the codec registry writes it; ``None``
    /// for a list or a record.
    pub fn scalar(&self) -> Option<String> {
        match self {
            Cell::Null => Some("null".to_string()),
            Cell::Bool(flag) => Some((if *flag { "true" } else { "false" }).to_string()),
            Cell::Int(int) => Some(int.to_string()),
            Cell::BigInt(text) => Some(text.clone()),
            Cell::Float(value) => Some(format::float_text(*value)),
            Cell::Str(text) => Some(text.clone()),
            Cell::Bytes(octets) => Some(String::from_utf8_lossy(octets).into_owned()),
            Cell::Moment(raw) => Some(format::moment_text(raw)),
            Cell::Decimal(text) => Some(text.clone()),
            Cell::Duration(ns) => Some(format::duration_text(*ns)),
            Cell::List(_) | Cell::Record(_) => None,
        }
    }

    /// Any value on one line, as a table cell writes it: a record ``k=v``
    /// comma-joined, a list its items comma-joined.
    pub fn inline(&self) -> String {
        if let Some(text) = self.scalar() {
            return text;
        }
        match self {
            Cell::Record(entries) => entries
                .iter()
                .map(|(name, item)| format!("{name}={}", item.inline()))
                .collect::<Vec<_>>()
                .join(", "),
            Cell::List(items) => items
                .iter()
                .map(Cell::inline)
                .collect::<Vec<_>>()
                .join(", "),
            _ => unreachable!("a scalar returned above"),
        }
    }

    /// True for a record: the shape a table's rows are made of.
    pub fn is_record(&self) -> bool {
        matches!(self, Cell::Record(_))
    }

    /// The record's fields, when the value is one.
    pub fn as_record(&self) -> Option<&[(String, Cell)]> {
        match self {
            Cell::Record(entries) => Some(entries),
            _ => None,
        }
    }

    /// The value behind a record's name, as ``dict.get`` answers: ``Null``
    /// when the record has no such field.
    pub fn get(&self, name: &str) -> Cell {
        match self {
            Cell::Record(entries) => entries
                .iter()
                .find(|(key, _)| key == name)
                .map(|(_, item)| item.clone())
                .unwrap_or(Cell::Null),
            _ => Cell::Null,
        }
    }
}
