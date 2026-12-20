//! The v0 type annotations: how they parse, what JSON they accept, how they write back.
//!
//! A type in the document is its annotation as text -- `str`, `list[str]`, `str | None`,
//! `Literal['a', 'b']` -- and this module is that text as a value: parse it, check a
//! JSON value against it, write it back the way the Python writer spells it. What a
//! type means for converting a *token typed on a command line* belongs to the binder
//! (task 31), not to the reader; here a value is already JSON.

use std::fmt;

use serde_json::Value;

use super::error::{json_kind, python_repr};

/// A type that did not parse, or a value a type does not accept, in its own words.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct TypeError {
    message: String,
}

impl TypeError {
    fn parse(text: &str) -> TypeError {
        TypeError {
            message: format!("cannot parse the type '{text}'"),
        }
    }

    /// The message, as the fixtures pin it.
    pub fn message(&self) -> &str {
        &self.message
    }
}

impl fmt::Display for TypeError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.message)
    }
}

impl std::error::Error for TypeError {}

/// A v0 type, as its text writes it (§3.1 of the IR document).
#[derive(Debug, Clone, PartialEq)]
pub enum TypeExpr {
    Bool,
    Int,
    Float,
    Decimal,
    Str,
    Path,
    PurePath,
    NoneType,
    /// `str | None`: a value of any member.
    Union(Vec<TypeExpr>),
    /// `list[str]`, `dict[str, int]`, `AsyncIterator[str]`: a head and its arguments.
    Generic {
        name: String,
        args: Vec<TypeExpr>,
    },
    /// `Literal['a', 'b']`: exactly one of these values.
    Literal(Vec<Value>),
    /// A named type -- an enum, a dataclass, a registered class. Its text carries no
    /// structure, so as a constraint it is open: the schema that knows the class is
    /// the one that constrains, not this reader (§3.1, "open, not an error").
    Named(String),
    /// The `...` in `tuple[Line, ...]`.
    Ellipsis,
}

/// Parse a type the way the document writes it.
pub fn parse(text: &str) -> Result<TypeExpr, TypeError> {
    let trimmed = text.trim();
    if trimmed.is_empty() {
        return Err(TypeError::parse(text));
    }
    parse_union(trimmed, text)
}

impl TypeExpr {
    /// The type as text: `parse(to_text())` is `parse` again, and `to_text(parse(x))`
    /// is `x` for every canonical spelling the writer produces.
    pub fn to_text(&self) -> String {
        match self {
            TypeExpr::Bool => "bool".to_string(),
            TypeExpr::Int => "int".to_string(),
            TypeExpr::Float => "float".to_string(),
            TypeExpr::Decimal => "Decimal".to_string(),
            TypeExpr::Str => "str".to_string(),
            TypeExpr::Path => "Path".to_string(),
            TypeExpr::PurePath => "PurePath".to_string(),
            TypeExpr::NoneType => "None".to_string(),
            TypeExpr::Ellipsis => "...".to_string(),
            TypeExpr::Named(name) => name.clone(),
            TypeExpr::Union(members) => {
                let members: Vec<String> = members.iter().map(TypeExpr::to_text).collect();
                members.join(" | ")
            }
            TypeExpr::Generic { name, args } => {
                let args: Vec<String> = args.iter().map(TypeExpr::to_text).collect();
                format!("{name}[{}]", args.join(", "))
            }
            TypeExpr::Literal(members) => {
                let members: Vec<String> = members.iter().map(python_repr).collect();
                format!("Literal[{}]", members.join(", "))
            }
        }
    }

    /// Whether a JSON value is of this type, per §3.1's constraints: booleans are
    /// booleans, integers are JSON integers (a float is not an int, and no value
    /// but a boolean is a bool), a union takes any member, a named type takes all.
    pub fn validate(&self, value: &Value) -> Result<(), TypeError> {
        match self {
            TypeExpr::Bool => expect(value, Value::is_boolean, self),
            TypeExpr::Int => match value {
                Value::Number(number) if !number.is_f64() => Ok(()),
                other => Err(self.mismatch(other)),
            },
            TypeExpr::Float | TypeExpr::Decimal => match value {
                Value::Number(_) => Ok(()),
                other => Err(self.mismatch(other)),
            },
            TypeExpr::Str | TypeExpr::Path | TypeExpr::PurePath => {
                expect(value, Value::is_string, self)
            }
            TypeExpr::NoneType => expect(value, Value::is_null, self),
            TypeExpr::Union(members) => {
                if members.iter().any(|member| member.validate(value).is_ok()) {
                    Ok(())
                } else {
                    Err(self.mismatch(value))
                }
            }
            TypeExpr::Literal(members) => {
                if members.contains(value) {
                    Ok(())
                } else {
                    let members: Vec<String> = members.iter().map(python_repr).collect();
                    Err(TypeError {
                        message: format!(
                            "expected one of [{}], found {}",
                            members.join(", "),
                            json_kind(value),
                        ),
                    })
                }
            }
            TypeExpr::Generic { name, args } => validate_generic(name, args, value, self),
            TypeExpr::Named(_) | TypeExpr::Ellipsis => Ok(()),
        }
    }

    fn mismatch(&self, found: &Value) -> TypeError {
        TypeError {
            message: format!("expected {}, found {}", self.to_text(), json_kind(found)),
        }
    }
}

fn expect<F>(value: &Value, accepts: F, expected: &TypeExpr) -> Result<(), TypeError>
where
    F: Fn(&Value) -> bool,
{
    if accepts(value) {
        Ok(())
    } else {
        Err(expected.mismatch(value))
    }
}

/// A generic head is a constraint only when this document's conversions know it;
/// anything else -- `AsyncIterator[str]`, a class with parameters -- is open.
fn validate_generic(
    name: &str,
    args: &[TypeExpr],
    value: &Value,
    expected: &TypeExpr,
) -> Result<(), TypeError> {
    match name {
        "list" | "List" | "Sequence" => match args.first() {
            None => Ok(()),
            Some(item) => each(value, |element| item.validate(element), expected),
        },
        "dict" | "Dict" | "Mapping" => match (args.get(1), value) {
            // The values carry the constraint: a JSON object's keys are strings
            // whatever the annotation says, so the key type constrains nothing here.
            (Some(item), Value::Object(map)) => {
                for element in map.values() {
                    item.validate(element)?;
                }
                Ok(())
            }
            (Some(_), other) => Err(expected.mismatch(other)),
            (None, _) => Ok(()),
        },
        "tuple" => validate_tuple(args, value, expected),
        _ => Ok(()),
    }
}

fn validate_tuple(args: &[TypeExpr], value: &Value, expected: &TypeExpr) -> Result<(), TypeError> {
    let items = match value {
        Value::Array(items) => items,
        other => return Err(expected.mismatch(other)),
    };
    match args.split_last() {
        None => Ok(()),
        Some((TypeExpr::Ellipsis, head)) => match head.first() {
            None => Ok(()),
            Some(item) => each(value, |element| item.validate(element), expected),
        },
        Some((last, head)) => {
            if head.len() + 1 != items.len() {
                return Err(expected.mismatch(value));
            }
            for (index, element) in items.iter().enumerate() {
                let item = head.get(index).unwrap_or(last);
                item.validate(element)?;
            }
            Ok(())
        }
    }
}

/// Check every element of an array against one constraint.
fn each<F>(value: &Value, check: F, expected: &TypeExpr) -> Result<(), TypeError>
where
    F: Fn(&Value) -> Result<(), TypeError>,
{
    match value {
        Value::Array(items) => {
            for item in items {
                check(item)?;
            }
            Ok(())
        }
        other => Err(expected.mismatch(other)),
    }
}

fn parse_union(text: &str, original: &str) -> Result<TypeExpr, TypeError> {
    let parts = split_top_level(text, '|');
    if parts.len() == 1 {
        return parse_atom(parts[0].trim(), original);
    }
    let mut members = Vec::with_capacity(parts.len());
    for part in parts {
        members.push(parse_atom(part.trim(), original)?);
    }
    Ok(TypeExpr::Union(members))
}

fn parse_atom(text: &str, original: &str) -> Result<TypeExpr, TypeError> {
    match text {
        "bool" => return Ok(TypeExpr::Bool),
        "int" => return Ok(TypeExpr::Int),
        "float" => return Ok(TypeExpr::Float),
        "Decimal" => return Ok(TypeExpr::Decimal),
        "str" => return Ok(TypeExpr::Str),
        "Path" => return Ok(TypeExpr::Path),
        "PurePath" => return Ok(TypeExpr::PurePath),
        "None" => return Ok(TypeExpr::NoneType),
        "..." => return Ok(TypeExpr::Ellipsis),
        _ => {}
    }
    if let Some(inner) = text
        .strip_prefix("Literal[")
        .and_then(|rest| rest.strip_suffix(']'))
    {
        return parse_literal(inner, original);
    }
    if let Some((name, args)) = split_generic(text) {
        let mut parsed = Vec::new();
        for argument in split_top_level(args, ',') {
            parsed.push(parse_union(argument.trim(), original)?);
        }
        return Ok(TypeExpr::Generic {
            name: name.to_string(),
            args: parsed,
        });
    }
    if is_identifier(text) {
        return Ok(TypeExpr::Named(text.to_string()));
    }
    Err(TypeError::parse(original))
}

fn parse_literal(inner: &str, original: &str) -> Result<TypeExpr, TypeError> {
    let mut members = Vec::new();
    for part in split_top_level(inner, ',') {
        members.push(parse_member(part.trim(), original)?);
    }
    Ok(TypeExpr::Literal(members))
}

fn parse_member(text: &str, original: &str) -> Result<Value, TypeError> {
    let quoted = (text.starts_with('\'') && text.ends_with('\'') && text.len() >= 2)
        || (text.starts_with('"') && text.ends_with('"') && text.len() >= 2);
    if quoted {
        return Ok(Value::String(unescape(&text[1..text.len() - 1])));
    }
    match text {
        "True" => return Ok(Value::Bool(true)),
        "False" => return Ok(Value::Bool(false)),
        "None" => return Ok(Value::Null),
        _ => {}
    }
    if let Ok(integer) = text.parse::<i64>() {
        return Ok(Value::from(integer));
    }
    let looks_like_a_float = text.contains('.') || text.contains('e') || text.contains('E');
    if looks_like_a_float
        && let Ok(float) = text.parse::<f64>()
        && float.is_finite()
    {
        return Ok(Value::from(float));
    }
    Err(TypeError::parse(original))
}

/// The escapes a `repr`-written string member can carry.
fn unescape(text: &str) -> String {
    let mut out = String::with_capacity(text.len());
    let mut characters = text.chars();
    while let Some(character) = characters.next() {
        if character != '\\' {
            out.push(character);
            continue;
        }
        match characters.next() {
            Some('n') => out.push('\n'),
            Some('r') => out.push('\r'),
            Some('t') => out.push('\t'),
            Some(other) => out.push(other),
            None => out.push('\\'),
        }
    }
    out
}

/// Split on a separator that sits outside every bracket and quotes: `A | B`,
/// `dict[str, int]`, `Literal['a, b']`.
fn split_top_level(text: &str, separator: char) -> Vec<&str> {
    let mut parts = Vec::new();
    let mut depth = 0usize;
    let mut quote: Option<char> = None;
    let mut start = 0;
    for (index, character) in text.char_indices() {
        match character {
            '\'' | '"' if quote.is_none() => quote = Some(character),
            closing if Some(closing) == quote => quote = None,
            // Inside a quoted member the brackets are text, not structure:
            // `Literal['[draft]']` must not unbalance the depth by luck.
            '[' | '(' if quote.is_none() => depth += 1,
            ']' | ')' if quote.is_none() => depth = depth.saturating_sub(1),
            other if other == separator && depth == 0 && quote.is_none() => {
                parts.push(&text[start..index]);
                start = index + other.len_utf8();
            }
            _ => {}
        }
    }
    parts.push(&text[start..]);
    parts
}

/// `list[str]` as `("list", "str")`, when the brackets balance to the end.
fn split_generic(text: &str) -> Option<(&str, &str)> {
    let open = text.find('[')?;
    let name = &text[..open];
    if !is_identifier(name) || !text.ends_with(']') {
        return None;
    }
    let mut depth = 0usize;
    let mut quote: Option<char> = None;
    for (offset, character) in text[open..].char_indices() {
        match character {
            '\'' | '"' if quote.is_none() => quote = Some(character),
            closing if Some(closing) == quote => quote = None,
            '[' if quote.is_none() => depth += 1,
            ']' if quote.is_none() => {
                depth = depth.saturating_sub(1);
                if depth == 0 && open + offset != text.len() - 1 {
                    return None;
                }
            }
            _ => {}
        }
    }
    Some((name, &text[open + 1..text.len() - 1]))
}

fn is_identifier(text: &str) -> bool {
    let mut characters = text.chars();
    match characters.next() {
        Some(first) if first.is_alphabetic() || first == '_' => {}
        _ => return false,
    }
    characters.all(|character| character.is_alphanumeric() || character == '_')
}
