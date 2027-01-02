//! The MCP tool a command is offered as: its name, its description and the
//! schema of its arguments.
//!
//! A tool is a projection of the declaration, so a reader of the IR can say
//! exactly what a client is told: the name is the path with underscores, the
//! description is the summary and the long description, and the input schema is
//! the JSON Schema of each input plus the `dry_run` switch every tool accepts.
//! The projection is the reference's `narthex/agents/tool.py`, from the same
//! facts -- the IR carries the inputs, their types, their defaults and their
//! choices.

use crate::ir::model::Input;
use crate::serde_json::{Map, Value, json};

use super::exposure::Target;

/// The `dry_run` property every tool carries: the switch says a plan's steps
/// run without their bodies.
pub const DRY_RUN: (&str, &str) = (
    "boolean",
    "Run the command's plan steps without their bodies.",
);

/// The MCP tool name of a command: its path joined with underscores.
#[must_use]
pub fn tool_name(target: &Target<'_>) -> String {
    target.tool_name()
}

/// The JSON Schema fragment of one input: what a value of its type arrives as.
///
/// A declared enumeration is an enumeration of its choices, and a sequence is
/// an array of its items; a mapping is an object, and a type the vocabulary does
/// not name is `{}` -- the client is told nothing rather than something untrue.
#[must_use]
pub fn schema(input: &Input) -> Value {
    if let Some(choices) = &input.choices {
        let mut fragment = Map::new();
        fragment.insert("enum".to_string(), Value::Array(choices.clone()));
        if choices.iter().all(Value::is_string) {
            fragment.insert("type".to_string(), json!("string"));
        }
        return Value::Object(fragment);
    }
    type_schema(input.r#type.trim())
}

/// The JSON Schema fragment of a type named the way the IR names it.
fn type_schema(text: &str) -> Value {
    let Some(base) = known_type(text) else {
        return json!({});
    };
    if let Some(item) = argument(
        base,
        &[
            "list", "List", "sequence", "Sequence", "set", "Set", "tuple", "Tuple",
        ],
    ) {
        return json!({ "type": "array", "items": type_schema(item) });
    }
    if argument(base, &["dict", "Dict", "mapping", "Mapping", "map", "Map"]).is_some() {
        return json!({ "type": "object" });
    }
    match base {
        "bool" => json!({ "type": "boolean" }),
        "int" => json!({ "type": "integer" }),
        "float" | "Decimal" => json!({ "type": "number" }),
        "str" | "Path" | "PathBuf" => json!({ "type": "string" }),
        _ => json!({}),
    }
}

/// The type a union narrows to: `str | None` is `str`, and a union of two real
/// types is nothing the vocabulary knows.
fn known_type(text: &str) -> Option<&str> {
    let members: Vec<&str> = text.split('|').map(str::trim).collect();
    match members.as_slice() {
        [only] => Some(only),
        [left, right] if *right == "None" => Some(left),
        [left, right] if *left == "None" => Some(right),
        _ => None,
    }
}

/// The one argument of `name[...]`, when `text` is that generic at all.
fn argument<'a>(text: &'a str, names: &[&str]) -> Option<&'a str> {
    let (head, rest) = text.split_once('[')?;
    if !names.contains(&head.trim()) {
        return None;
    }
    let inner = rest.strip_suffix(']')?;
    // `tuple[str, ...]` names its item first; the rest says how many.
    Some(inner.split(',').next().unwrap_or(inner).trim())
}

/// `name`, `description` and `inputSchema` of one exposed command, as an MCP
/// client is told about it.
///
/// What the IR cannot say is recorded rather than guessed: an input whose
/// default is `null` is projected without a `default`, which is what a
/// `default_factory` input means and what an explicit `= None` would not (the
/// document carries one `default` field for both, so the two are
/// indistinguishable from it -- a follow-up noted in task-96).
#[must_use]
pub fn tool_definition(target: &Target<'_>) -> Value {
    let command = &target.mount.command;
    let name = target.tool_name();
    let description = [command.summary.trim(), command.description.trim()]
        .into_iter()
        .filter(|part| !part.is_empty())
        .collect::<Vec<_>>()
        .join("\n\n");
    let mut properties = Map::new();
    let mut required: Vec<Value> = Vec::new();
    for param in &command.params {
        let mut fragment = match schema(param) {
            Value::Object(map) => map,
            other => {
                let mut map = Map::new();
                map.insert("value".to_string(), other);
                map
            }
        };
        if let Some(help) = &param.help {
            fragment.insert("description".to_string(), json!(help));
        }
        if !param.required && !param.default.is_null() {
            fragment.insert("default".to_string(), param.default.clone());
        }
        properties.insert(param.name.clone(), Value::Object(fragment));
        if param.required {
            required.push(json!(param.name));
        }
    }
    let mut dry_run = Map::new();
    dry_run.insert("type".to_string(), json!(DRY_RUN.0));
    dry_run.insert("description".to_string(), json!(DRY_RUN.1));
    let dry_run_name = "dry_run";
    properties.insert(dry_run_name.to_string(), Value::Object(dry_run));

    let mut schema = Map::new();
    schema.insert("type".to_string(), json!("object"));
    schema.insert("properties".to_string(), Value::Object(properties));
    schema.insert("required".to_string(), Value::Array(required));
    schema.insert("additionalProperties".to_string(), json!(false));

    let mut tool = Map::new();
    tool.insert("name".to_string(), json!(name));
    tool.insert(
        "description".to_string(),
        json!(if description.is_empty() {
            name.clone()
        } else {
            description
        }),
    );
    tool.insert("inputSchema".to_string(), Value::Object(schema));
    Value::Object(tool)
}
