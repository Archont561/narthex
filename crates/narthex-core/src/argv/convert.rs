//! The built-in conversions: how a token typed on the command line becomes
//! the value of an input (doc-31 §2 moves this half to Rust; task-31 scope
//! (e) covers int, float, bool, str, `Literal`, choices and list items).
//!
//! Every refusal is worded the way `narthex.core.conversion` words it --
//! `invalid value for {what}: {reason}` with Python's own reason texts -- so
//! a line refused here reads exactly as the reference refuses it. A type the
//! built-ins do not know passes the token through as a string, which is what
//! an unregistered conversion does in Python; a field's own `convert=` codec
//! is out of scope for this task.

use serde_json::Value;

use crate::ir::model::Input;
use crate::ir::types::TypeExpr;

use super::Refusal;
use super::annotation::ConversionType;
use super::suggest::near;
use super::vocab::py_str;

/// The words a token says `True` with; `FALSE` is their opposites.
const TRUE: [&str; 4] = ["true", "1", "yes", "on"];
const FALSE: [&str; 4] = ["false", "0", "no", "off"];

/// One raw token to the value of `param`, refused with `what` when it is not
/// one: the conversion of the field's type, item by item for a sequence.
pub fn for_param(param: &Input, raw: &str, what: &str) -> Result<Value, Refusal> {
    scalar(&param.r#type, param.choices.as_deref(), raw, what)
}

/// One word of a sequence input through its item's conversion: the field's
/// `choices` are the item's, as Python's `choices_of(item)` reads them.
pub fn for_item(param: &Input, raw: &str, what: &str) -> Result<Value, Refusal> {
    scalar(
        &item_type(&param.r#type),
        param.choices.as_deref(),
        raw,
        what,
    )
}

/// The element type of a sequence annotation, `str` when it has none --
/// Python's `item_type`.
fn item_type(type_text: &str) -> String {
    ConversionType::parse(type_text)
        .map(|annotation| annotation.conversion_annotation(true).to_text())
        .unwrap_or_else(|_| "str".to_string())
}

/// One raw token to the value of a scalar type; `choices`, when the type
/// declares any, is the membership test that comes first (an enum or a
/// `Literal` converts by its members, as Python's converter is registered).
pub fn scalar(
    type_text: &str,
    choices: Option<&[Value]>,
    raw: &str,
    what: &str,
) -> Result<Value, Refusal> {
    let inner = inner(type_text, choices, raw);
    inner.map_err(|message| Refusal::new(format!("invalid value for {what}: {message}")))
}

fn inner(type_text: &str, choices: Option<&[Value]>, raw: &str) -> Result<Value, String> {
    let Ok(annotation) = ConversionType::parse(type_text) else {
        return Ok(Value::String(raw.to_string()));
    };
    inner_expr(annotation.conversion_annotation(false), choices, raw)
}

fn inner_expr(expr: &TypeExpr, choices: Option<&[Value]>, raw: &str) -> Result<Value, String> {
    match expr {
        TypeExpr::Bool => boolean(raw),
        TypeExpr::Int => integer(raw),
        TypeExpr::Float => real(raw),
        TypeExpr::Str => Ok(Value::String(raw.to_string())),
        TypeExpr::Literal(members) => member(raw, members),
        TypeExpr::Union(members) => {
            let rest: Vec<&TypeExpr> = members
                .iter()
                .filter(|member| !matches!(member, TypeExpr::NoneType))
                .collect();
            if rest.len() == 1 && members.len() > 1 {
                inner_expr(rest[0], choices, raw)
            } else {
                Ok(Value::String(raw.to_string()))
            }
        }
        _ => match choices {
            Some(allowed) if !allowed.is_empty() => member(raw, allowed),
            _ => Ok(Value::String(raw.to_string())),
        },
    }
}

/// `bool`: `true`, `1`, `yes` and `on` are true, their opposites false.
fn boolean(raw: &str) -> Result<Value, String> {
    let low = raw.trim().to_lowercase();
    if TRUE.contains(&low.as_str()) {
        return Ok(Value::Bool(true));
    }
    if FALSE.contains(&low.as_str()) {
        return Ok(Value::Bool(false));
    }
    Err(format!("{} is not a boolean", py_str(raw)))
}

/// `int`: what `int()` makes of the token -- surrounding whitespace, one
/// sign, digits with underscores between them -- and `int()`'s own error.
fn integer(raw: &str) -> Result<Value, String> {
    python_int(raw)
        .ok_or_else(|| format!("invalid literal for int() with base 10: {}", py_str(raw)))
}

/// `float`: what `float()` makes of the token -- the same normalization, the
/// `inf`/`nan` spellings, and `float()`'s own error.
fn real(raw: &str) -> Result<Value, String> {
    python_float(raw)
        .map(Value::from)
        .ok_or_else(|| format!("could not convert string to float: {}", py_str(raw)))
}

/// A token inside the choices: the member itself (a member of an enumeration
/// or the `Literal` value), or the wording `not_one_of` gives -- the list and
/// the one it nearly was, at difflib's value cutoff of 0.6.
fn member(raw: &str, allowed: &[Value]) -> Result<Value, String> {
    let token = Value::String(raw.to_string());
    if let Some(found) = allowed.iter().find(|choice| **choice == token) {
        return Ok(found.clone());
    }
    let texts: Vec<String> = allowed.iter().map(as_text).collect();
    let hint = match near(raw, &texts, 0.6) {
        Some(close) => format!("; did you mean {}?", py_str(&close)),
        None => String::new(),
    };
    let list = crate::ir::error::python_repr(&Value::Array(allowed.to_vec()));
    Err(format!("{} is not one of {list}{hint}", py_str(raw)))
}

/// A choice as Python's `str()` of it: a string itself, anything else as
/// `repr` writes it (unquoted, since a number's repr is its `str`).
fn as_text(value: &Value) -> String {
    match value {
        Value::String(text) => text.clone(),
        other => crate::ir::error::python_repr(other),
    }
}

/// `int(raw)`: `Some` of the value, `None` on anything the constructor
/// refuses. The value is exact through `u64`; wider than that it falls to
/// `f64`, the widest number JSON has without an arbitrary-precision feature.
fn python_int(raw: &str) -> Option<Value> {
    let text = raw.trim();
    let (negative, digits) = match text.strip_prefix('-') {
        Some(rest) => (true, rest),
        None => (false, text.strip_prefix('+').unwrap_or(text)),
    };
    let clean = between_digits(digits)?;
    if clean.is_empty() {
        return None;
    }
    if let Ok(magnitude) = clean.parse::<u128>() {
        if !negative {
            if let Ok(small) = u64::try_from(magnitude) {
                return Some(Value::from(small));
            }
            return Some(Value::from(magnitude as f64));
        }
        if let Ok(small) = i128::try_from(magnitude).and_then(|value| i64::try_from(-value)) {
            return Some(Value::from(small));
        }
        if let Ok(value) = i128::try_from(magnitude) {
            return Some(Value::from(-(value as f64)));
        }
        return Some(Value::from(-(magnitude as f64)));
    }
    // Wider than any integer JSON holds exactly: the same digits as a
    // float, which is what the engine's own JSON writer would round to.
    let magnitude = clean.parse::<f64>().ok()?;
    Some(Value::from(if negative { -magnitude } else { magnitude }))
}

/// Digits with underscores only between digits -- `5_5` yes, `_5`, `5_` and
/// `5__5` no -- returned without the underscores, or `None`.
fn between_digits(digits: &str) -> Option<String> {
    if digits.is_empty() || !digits.chars().any(|c| c.is_ascii_digit()) {
        return None;
    }
    let mut clean = String::with_capacity(digits.len());
    let mut previous_digit = false;
    for character in digits.chars() {
        if character.is_ascii_digit() {
            clean.push(character);
            previous_digit = true;
        } else if character == '_' && previous_digit {
            previous_digit = false;
        } else {
            return None;
        }
    }
    // A trailing underscore leaves `previous_digit` false, which the loop
    // would only see on the next character -- so the end matters too.
    if !previous_digit {
        return None;
    }
    Some(clean)
}

/// `float(raw)`: `Some` of the value, `None` on anything the constructor
/// refuses.
fn python_float(raw: &str) -> Option<f64> {
    let text = raw.trim();
    if text.is_empty() {
        return None;
    }
    // The `inf`/`infinity`/`nan` spellings, as `float()` reads them: words,
    // checked before the numeric spelling below ever sees them.
    let lowered = text.to_lowercase();
    let unsigned = lowered.strip_prefix(['-', '+']).unwrap_or(&lowered);
    if unsigned == "inf" || unsigned == "infinity" {
        return Some(if lowered.starts_with('-') {
            f64::NEG_INFINITY
        } else {
            f64::INFINITY
        });
    }
    if unsigned == "nan" {
        return Some(f64::NAN);
    }
    // A number carries its own sign through the spelling, so it is read once.
    let clean = between_digits_float(text)?;
    parse_decimal(&clean)
}

/// Underscores stripped from a float spelling, with `float()`'s placement
/// rule, and the spellings Rust does not take (`5.`, `5.e3`) written the way
/// Python's constructor reads them.
fn between_digits_float(text: &str) -> Option<String> {
    let mut clean = String::with_capacity(text.len());
    let mut previous_digit = false;
    for character in text.chars() {
        if character.is_ascii_digit() {
            clean.push(character);
            previous_digit = true;
            continue;
        }
        match character {
            '_' if previous_digit => previous_digit = false,
            '.' | 'e' | 'E' | '+' | '-' => {
                previous_digit = false;
                clean.push(character);
            }
            _ => return None,
        }
    }
    // An underscore only counts between digits, so a trailing one ends a
    // spelling `float()` refuses.
    if text.ends_with('_') {
        return None;
    }
    Some(fix_exponents(&clean))
}

/// `5.` and `5.e3` spelled the way a float parser reads them.
fn fix_exponents(text: &str) -> String {
    if let Some(at) = text.find(['e', 'E']) {
        let (head, tail) = text.split_at(at);
        if head.ends_with('.') {
            return format!("{head}0{tail}");
        }
        return text.to_string();
    }
    if text.ends_with('.') {
        return format!("{text}0");
    }
    text.to_string()
}

/// One float body (no whitespace, no underscores, keywords handled) through
/// the platform's parser, which rounds as `strtod` does.
fn parse_decimal(body: &str) -> Option<f64> {
    body.parse::<f64>().ok()
}

#[cfg(test)]
mod tests {
    use serde_json::Value;

    use super::{python_float, python_int};

    #[test]
    fn integers_awk_python() {
        assert_eq!(python_int("5"), Some(Value::from(5)));
        assert_eq!(python_int("-5"), Some(Value::from(-5)));
        assert_eq!(python_int("+5"), Some(Value::from(5)));
        assert_eq!(python_int(" 5 "), Some(Value::from(5)));
        assert_eq!(python_int("5_5"), Some(Value::from(55)));
        assert_eq!(python_int("-"), None);
        assert_eq!(python_int("5_"), None);
        assert_eq!(python_int("_5"), None);
        assert_eq!(python_int("x"), None);
        assert_eq!(python_int("5.5"), None);
    }

    #[test]
    fn floats_awk_python() {
        assert_eq!(python_float("5.5"), Some(5.5));
        assert_eq!(python_float("5."), Some(5.0));
        assert_eq!(python_float(".5"), Some(0.5));
        assert_eq!(python_float("-.5"), Some(-0.5));
        assert_eq!(python_float("1_0"), Some(10.0));
        assert_eq!(python_float("1e3"), Some(1000.0));
        assert_eq!(python_float("inf"), Some(f64::INFINITY));
        assert!(python_float("nan").is_some_and(f64::is_nan));
        assert_eq!(python_float("x"), None);
        assert_eq!(python_float(""), None);
    }
}
