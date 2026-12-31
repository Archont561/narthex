//! What the reader refuses, in the messages the IR document specifies.
//!
//! Every message names the JSON path of the place it was found (`commands[3].command.params[1]`),
//! so the refusal is an error the reader can act on rather than "invalid document".
//! The refusal fixtures pin these messages to the explicitly strict Python
//! schema validator, including the missing and unsupported version forms.

use std::fmt;

use serde_json::Value;

/// Where in the document an error was found, spelled the way the IR document spells it.
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct JsonPath(Vec<Seg>);

#[derive(Debug, Clone, PartialEq, Eq)]
enum Seg {
    Key(String),
    Index(usize),
}

impl JsonPath {
    /// The document itself: what an error at the top level names.
    pub fn root() -> Self {
        JsonPath(Vec::new())
    }

    /// This place under a key: `path.key("params")`.
    pub fn key(&self, key: &str) -> JsonPath {
        let mut segments = self.0.clone();
        segments.push(Seg::Key(key.to_string()));
        JsonPath(segments)
    }

    /// This place under an array slot: `path.index(3)` for `commands[3]`.
    pub fn index(&self, index: usize) -> JsonPath {
        let mut segments = self.0.clone();
        segments.push(Seg::Index(index));
        JsonPath(segments)
    }
}

impl fmt::Display for JsonPath {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        if self.0.is_empty() {
            return f.write_str("the root");
        }
        let mut first = true;
        for segment in &self.0 {
            match segment {
                Seg::Key(key) => {
                    if !first {
                        f.write_str(".")?;
                    }
                    f.write_str(key)?;
                    first = false;
                }
                Seg::Index(index) => write!(f, "[{index}]")?,
            }
        }
        Ok(())
    }
}

/// A document the reader refuses, with the message it says.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ReadError {
    message: String,
}

impl ReadError {
    pub(crate) fn new(message: String) -> ReadError {
        ReadError { message }
    }

    pub(crate) fn missing_version() -> ReadError {
        ReadError::new("missing IR version; expected 1".to_string())
    }

    pub(crate) fn unsupported_version(found: &str) -> ReadError {
        let message = format!("unsupported IR version {found}; this narthex reads 1");
        ReadError::new(message)
    }

    pub(crate) fn unknown_key(key: &str, at: &JsonPath) -> ReadError {
        ReadError::new(format!("unknown key '{key}' at {at}"))
    }

    pub(crate) fn missing_key(key: &str, at: &JsonPath) -> ReadError {
        ReadError::new(format!("missing required key '{key}' at {at}"))
    }

    pub(crate) fn expected(what: &str, at: &JsonPath, found: &str) -> ReadError {
        ReadError::new(format!("expected {what} at {at}, found {found}"))
    }

    /// The message, as the fixtures pin it.
    pub fn message(&self) -> &str {
        &self.message
    }
}

impl fmt::Display for ReadError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.message)
    }
}

impl std::error::Error for ReadError {}

/// The name a JSON value goes by in a refusal: `object`, `array`, `string`, `boolean`,
/// `integer`, `number`, `null`. A boolean is never an integer here, as in Python.
pub(crate) fn json_kind(value: &Value) -> &'static str {
    match value {
        Value::Null => "null",
        Value::Bool(_) => "boolean",
        Value::Number(number) => {
            if number.is_f64() {
                "number"
            } else {
                "integer"
            }
        }
        Value::String(_) => "string",
        Value::Array(_) => "array",
        Value::Object(_) => "object",
    }
}

/// How Python spells a value in the unsupported-version message: `repr()` for the
/// types a version can be, so `unsupported IR version '1'` reads as Python wrote it.
pub(crate) fn python_repr(value: &Value) -> String {
    match value {
        Value::Null => "None".to_string(),
        Value::Bool(true) => "True".to_string(),
        Value::Bool(false) => "False".to_string(),
        Value::Number(number) => {
            if let Some(integer) = number.as_i64() {
                integer.to_string()
            } else if let Some(integer) = number.as_u64() {
                integer.to_string()
            } else {
                python_float(number.as_f64().unwrap_or(f64::NAN))
            }
        }
        Value::String(text) => python_str(text),
        Value::Array(items) => {
            let items: Vec<String> = items.iter().map(python_repr).collect();
            format!("[{}]", items.join(", "))
        }
        Value::Object(map) => {
            let mut items = Vec::with_capacity(map.len());
            for (key, item) in map {
                items.push(format!("{}: {}", python_str(key), python_repr(item)));
            }
            format!("{{{}}}", items.join(", "))
        }
    }
}

/// Python's `repr()` of a float: always a decimal point, exponent notation from
/// a decimal exponent below -4 or from 16 up, `+` and two digits in the exponent.
fn python_float(value: f64) -> String {
    if value.is_nan() {
        return "nan".to_string();
    }
    if value.is_infinite() {
        return if value > 0.0 {
            "inf".to_string()
        } else {
            "-inf".to_string()
        };
    }
    if value == 0.0 {
        return if value.is_sign_negative() {
            "-0.0".to_string()
        } else {
            "0.0".to_string()
        };
    }
    let scientific = format!("{value:e}");
    let exponent: i64 = scientific
        .split_once('e')
        .and_then(|(_, tail)| tail.parse().ok())
        .unwrap_or(0);
    if value.fract() == 0.0 && value.abs() < 1e16 {
        return format!("{value:.1}");
    }
    if !(-4..16).contains(&exponent) {
        let (mantissa, tail) = scientific
            .split_once('e')
            .expect("format always has an exponent");
        let exponent: i64 = tail.parse().expect("format always has a number");
        let sign = if exponent < 0 { "-" } else { "+" };
        return format!("{mantissa}e{sign}{:02}", exponent.unsigned_abs());
    }
    let mut text = format!("{value}");
    if !text.contains('.') && !text.contains('e') {
        text.push_str(".0");
    }
    text
}

/// Python's `repr()` of a string, including its quote choice and escapes.
fn python_str(text: &str) -> String {
    // CPython prefers single quotes, but uses double quotes when that avoids
    // escaping an apostrophe and the string contains no double quote.
    let quote = if text.contains('\'') && !text.contains('"') {
        '"'
    } else {
        '\''
    };
    let mut out = String::with_capacity(text.len() + 2);
    out.push(quote);
    for character in text.chars() {
        match character {
            other if other == quote => {
                out.push('\\');
                out.push(other);
            }
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            control if (control as u32) < 0x20 || control as u32 == 0x7f => {
                out.push_str(&format!("\\x{:02x}", control as u32));
            }
            '\'' | '"' => out.push(character),
            other => {
                let code = other as u32;
                if other.escape_debug().to_string() == other.to_string() {
                    out.push(other);
                } else if code <= 0xff {
                    out.push_str(&format!("\\x{code:02x}"));
                } else if code <= 0xffff {
                    out.push_str(&format!("\\u{code:04x}"));
                } else {
                    out.push_str(&format!("\\U{code:08x}"));
                }
            }
        }
    }
    out.push(quote);
    out
}
