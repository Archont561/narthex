//! The strict reader: every key known, every required key there, the version refused
//! exactly as the Python reference refuses it.
//!
//! Three refusals, in the order the IR document names them: an unknown key is an
//! error naming its JSON path, a missing required key is an error naming the path
//! of the place it was needed, and a value of the wrong JSON shape is an error
//! naming both. The version messages are `core.serialize.version()`'s, byte for byte.

use serde_json::{Map, Value};

use super::error::{JsonPath, ReadError, json_kind, python_repr};
use super::model::{Dependency, Descriptor, Document, Full, Hook, IR_VERSION, Input, Mount};
use super::model::{Node, Problem, Renderer, Return, Setting, Settings};

/// Read the manifest text of a document.
pub fn read_document(text: &str) -> Result<Document, ReadError> {
    let value: Value = serde_json::from_str(text)
        .map_err(|error| ReadError::new(format!("the document is not JSON: {error}")))?;
    document(value)
}

/// Read a document that is already JSON.
pub fn document(value: Value) -> Result<Document, ReadError> {
    let at = JsonPath::root();
    let root = object(value, &at)?;
    let ir = version(&root)?;
    let node = node(&root, true, &at)?;
    let defs = match root.get("$defs") {
        None => None,
        Some(value) => Some(object(value.clone(), &at.key("$defs"))?),
    };
    Ok(Document { ir, node, defs })
}

/// The version marker: missing and unsupported both refused, the second with
/// Python's `repr()` of whatever was found, so the message matches byte for byte.
fn version(root: &Map<String, Value>) -> Result<u32, ReadError> {
    let value = match root.get("ir") {
        None => return Err(ReadError::missing_version()),
        Some(value) => value,
    };
    let supported = match value {
        Value::Number(number) => {
            !number.is_f64() && number.as_u64() == Some(u64::from(IR_VERSION))
        }
        _ => false,
    };
    if supported {
        return Ok(IR_VERSION);
    }
    Err(ReadError::unsupported_version(&python_repr(value)))
}

/// Every key a document may carry at this depth: `$defs` and `ir` are root's alone.
fn node_keys(is_root: bool) -> Vec<&'static str> {
    let mut keys = vec![
        "kind",
        "name",
        "help",
        "mcp",
        "hooks",
        "renderers",
        "command",
        "commands",
        "apps",
        "problems",
        "settings",
    ];
    if is_root {
        keys.push("ir");
        keys.push("$defs");
    }
    keys
}

/// The keys that make a node a building node; a node with none of them is its problems.
const FULL_KEYS: [&str; 8] = [
    "help",
    "mcp",
    "hooks",
    "renderers",
    "command",
    "commands",
    "apps",
    "settings",
];

fn node(map: &Map<String, Value>, is_root: bool, at: &JsonPath) -> Result<Node, ReadError> {
    unknown_keys(map, at, &node_keys(is_root))?;
    let kind = string_at(map, "kind", at)?;
    let name = string_at(map, "name", at)?;
    let problems = required_list(map, "problems", at, problem)?;
    let building = FULL_KEYS.iter().any(|key| map.contains_key(*key));
    let full = if building {
        Some(Full {
            help: string_at(map, "help", at)?,
            mcp: nullable_boolean_at(map, "mcp", at)?,
            hooks: required_list(map, "hooks", at, hook)?,
            renderers: required_list(map, "renderers", at, renderer)?,
            command: nullable_object(map, "command", at, descriptor)?,
            commands: required_list(map, "commands", at, mount)?,
            apps: required_list(map, "apps", at, |value, at| {
                let map = object(value, at)?;
                node(&map, false, at)
            })?,
        })
    } else {
        None
    };
    let settings = match map.get("settings") {
        None => None,
        Some(Value::Null) => Some(None),
        Some(value) => Some(Some(settings_body(value.clone(), &at.key("settings"))?)),
    };
    Ok(Node {
        kind,
        name,
        full,
        problems,
        settings,
    })
}

fn mount(value: Value, at: &JsonPath) -> Result<Mount, ReadError> {
    let map = object(value, at)?;
    unknown_keys(&map, at, &["kind", "name", "command"])?;
    Ok(Mount {
        kind: string_at(&map, "kind", at)?,
        name: string_at(&map, "name", at)?,
        command: descriptor(required(&map, "command", at)?, &at.key("command"))?,
    })
}

fn descriptor(value: Value, at: &JsonPath) -> Result<Descriptor, ReadError> {
    let map = object(value, at)?;
    unknown_keys(
        &map,
        at,
        &[
            "kind",
            "name",
            "summary",
            "description",
            "returns",
            "mcp",
            "builtin",
            "context",
            "params",
            "depends",
            "module",
            "qualname",
            "file",
            "line",
            "source",
            "problems",
        ],
    )?;
    Ok(Descriptor {
        kind: string_at(&map, "kind", at)?,
        name: string_at(&map, "name", at)?,
        summary: string_at(&map, "summary", at)?,
        description: string_at(&map, "description", at)?,
        returns: return_node(required(&map, "returns", at)?, &at.key("returns"))?,
        mcp: nullable_boolean_at(&map, "mcp", at)?,
        builtin: boolean_at(&map, "builtin", at)?,
        context: boolean_at(&map, "context", at)?,
        params: required_list(&map, "params", at, input)?,
        depends: required_list(&map, "depends", at, dependency)?,
        module: nullable_string_at(&map, "module", at)?,
        qualname: nullable_string_at(&map, "qualname", at)?,
        file: optional_string_at(&map, "file", at)?,
        line: optional_integer_at(&map, "line", at)?,
        source: optional_string_at(&map, "source", at)?,
        problems: required_list(&map, "problems", at, problem)?,
    })
}

fn input(value: Value, at: &JsonPath) -> Result<Input, ReadError> {
    let map = object(value, at)?;
    unknown_keys(
        &map,
        at,
        &[
            "kind",
            "name",
            "type",
            "positional",
            "flag",
            "required",
            "default",
            "choices",
            "help",
            "prompt",
            "secret",
            "env",
            "declared",
            "variadic",
        ],
    )?;
    Ok(Input {
        kind: string_at(&map, "kind", at)?,
        name: string_at(&map, "name", at)?,
        r#type: string_at(&map, "type", at)?,
        positional: boolean_at(&map, "positional", at)?,
        flag: nullable_string_at(&map, "flag", at)?,
        required: boolean_at(&map, "required", at)?,
        default: required(&map, "default", at)?,
        choices: nullable_list(&map, "choices", at, opaque)?,
        help: nullable_string_at(&map, "help", at)?,
        prompt: nullable_string_at(&map, "prompt", at)?,
        secret: boolean_at(&map, "secret", at)?,
        env: nullable_string_at(&map, "env", at)?,
        declared: string_at(&map, "declared", at)?,
        variadic: boolean_at(&map, "variadic", at)?,
    })
}

fn return_node(value: Value, at: &JsonPath) -> Result<Return, ReadError> {
    let map = object(value, at)?;
    unknown_keys(&map, at, &["kind", "type", "qualnames"])?;
    Ok(Return {
        kind: string_at(&map, "kind", at)?,
        r#type: nullable_string_at(&map, "type", at)?,
        qualnames: required_list(&map, "qualnames", at, string)?,
    })
}

fn dependency(value: Value, at: &JsonPath) -> Result<Dependency, ReadError> {
    let map = object(value, at)?;
    unknown_keys(
        &map,
        at,
        &[
            "kind",
            "name",
            "module",
            "qualname",
            "file",
            "line",
            "returns",
            "use_cache",
        ],
    )?;
    Ok(Dependency {
        kind: string_at(&map, "kind", at)?,
        name: string_at(&map, "name", at)?,
        module: nullable_string_at(&map, "module", at)?,
        qualname: nullable_string_at(&map, "qualname", at)?,
        file: optional_string_at(&map, "file", at)?,
        line: optional_integer_at(&map, "line", at)?,
        returns: return_node(required(&map, "returns", at)?, &at.key("returns"))?,
        use_cache: boolean_at(&map, "use_cache", at)?,
    })
}

fn hook(value: Value, at: &JsonPath) -> Result<Hook, ReadError> {
    let map = object(value, at)?;
    unknown_keys(
        &map,
        at,
        &[
            "kind",
            "name",
            "module",
            "qualname",
            "file",
            "line",
            "source",
            "returns",
            "when",
        ],
    )?;
    Ok(Hook {
        kind: string_at(&map, "kind", at)?,
        name: string_at(&map, "name", at)?,
        module: nullable_string_at(&map, "module", at)?,
        qualname: nullable_string_at(&map, "qualname", at)?,
        file: optional_string_at(&map, "file", at)?,
        line: optional_integer_at(&map, "line", at)?,
        source: optional_string_at(&map, "source", at)?,
        returns: return_node(required(&map, "returns", at)?, &at.key("returns"))?,
        when: string_at(&map, "when", at)?,
    })
}

fn renderer(value: Value, at: &JsonPath) -> Result<Renderer, ReadError> {
    let map = object(value, at)?;
    unknown_keys(
        &map,
        at,
        &[
            "kind",
            "name",
            "module",
            "qualname",
            "file",
            "line",
            "source",
            "returns",
        ],
    )?;
    Ok(Renderer {
        kind: string_at(&map, "kind", at)?,
        name: string_at(&map, "name", at)?,
        module: nullable_string_at(&map, "module", at)?,
        qualname: nullable_string_at(&map, "qualname", at)?,
        file: optional_string_at(&map, "file", at)?,
        line: optional_integer_at(&map, "line", at)?,
        source: optional_string_at(&map, "source", at)?,
        returns: return_node(required(&map, "returns", at)?, &at.key("returns"))?,
    })
}

fn problem(value: Value, at: &JsonPath) -> Result<Problem, ReadError> {
    let map = object(value, at)?;
    unknown_keys(&map, at, &["kind", "path", "message", "file", "line"])?;
    Ok(Problem {
        kind: string_at(&map, "kind", at)?,
        path: required_list(&map, "path", at, string)?,
        message: string_at(&map, "message", at)?,
        file: optional_string_at(&map, "file", at)?,
        line: optional_integer_at(&map, "line", at)?,
    })
}

fn settings_body(value: Value, at: &JsonPath) -> Result<Settings, ReadError> {
    let map = object(value, at)?;
    unknown_keys(&map, at, &["kind", "name", "format", "fields"])?;
    Ok(Settings {
        kind: string_at(&map, "kind", at)?,
        name: string_at(&map, "name", at)?,
        format: string_at(&map, "format", at)?,
        fields: required_list(&map, "fields", at, setting)?,
    })
}

fn setting(value: Value, at: &JsonPath) -> Result<Setting, ReadError> {
    let map = object(value, at)?;
    unknown_keys(
        &map,
        at,
        &["kind", "name", "type", "default", "secret", "help"],
    )?;
    Ok(Setting {
        kind: string_at(&map, "kind", at)?,
        name: string_at(&map, "name", at)?,
        r#type: string_at(&map, "type", at)?,
        default: required(&map, "default", at)?,
        secret: boolean_at(&map, "secret", at)?,
        help: nullable_string_at(&map, "help", at)?,
    })
}

/// A key every shape refuses when it is not one of its own, in the document's order.
fn unknown_keys(map: &Map<String, Value>, at: &JsonPath, known: &[&str]) -> Result<(), ReadError> {
    for key in map.keys() {
        if !known.contains(&key.as_str()) {
            return Err(ReadError::unknown_key(key, at));
        }
    }
    Ok(())
}

fn required(map: &Map<String, Value>, key: &str, at: &JsonPath) -> Result<Value, ReadError> {
    map.get(key)
        .cloned()
        .ok_or_else(|| ReadError::missing_key(key, at))
}

fn object(value: Value, at: &JsonPath) -> Result<Map<String, Value>, ReadError> {
    match value {
        Value::Object(map) => Ok(map),
        other => Err(ReadError::expected("object", at, json_kind(&other))),
    }
}

fn string(value: Value, at: &JsonPath) -> Result<String, ReadError> {
    match value {
        Value::String(text) => Ok(text),
        other => Err(ReadError::expected("string", at, json_kind(&other))),
    }
}

fn nullable_string(value: Value, at: &JsonPath) -> Result<Option<String>, ReadError> {
    match value {
        Value::Null => Ok(None),
        Value::String(text) => Ok(Some(text)),
        other => Err(ReadError::expected("string or null", at, json_kind(&other))),
    }
}

fn boolean(value: Value, at: &JsonPath) -> Result<bool, ReadError> {
    match value {
        Value::Bool(flag) => Ok(flag),
        other => Err(ReadError::expected("boolean", at, json_kind(&other))),
    }
}

fn nullable_boolean(value: Value, at: &JsonPath) -> Result<Option<bool>, ReadError> {
    match value {
        Value::Null => Ok(None),
        Value::Bool(flag) => Ok(Some(flag)),
        other => Err(ReadError::expected(
            "boolean or null",
            at,
            json_kind(&other),
        )),
    }
}

fn integer(value: Value, at: &JsonPath) -> Result<i64, ReadError> {
    let found = json_kind(&value);
    match value {
        Value::Number(number) => {
            if let Some(value) = number.as_i64() {
                Ok(value)
            } else if let Some(value) = number.as_u64() {
                i64::try_from(value).map_err(|_| ReadError::expected("integer", at, found))
            } else {
                Err(ReadError::expected("integer", at, found))
            }
        }
        _ => Err(ReadError::expected("integer", at, found)),
    }
}

fn list<T, F>(value: Value, at: &JsonPath, item: F) -> Result<Vec<T>, ReadError>
where
    F: Fn(Value, &JsonPath) -> Result<T, ReadError>,
{
    match value {
        Value::Array(items) => {
            let mut read = Vec::with_capacity(items.len());
            for (index, value) in items.into_iter().enumerate() {
                read.push(item(value, &at.index(index))?);
            }
            Ok(read)
        }
        other => Err(ReadError::expected("array", at, json_kind(&other))),
    }
}

/// Choices carry no type of their own; the elements pass through unread.
fn opaque(value: Value, _at: &JsonPath) -> Result<Value, ReadError> {
    Ok(value)
}

fn string_at(map: &Map<String, Value>, key: &str, at: &JsonPath) -> Result<String, ReadError> {
    string(required(map, key, at)?, &at.key(key))
}

fn nullable_string_at(
    map: &Map<String, Value>,
    key: &str,
    at: &JsonPath,
) -> Result<Option<String>, ReadError> {
    nullable_string(required(map, key, at)?, &at.key(key))
}

fn boolean_at(map: &Map<String, Value>, key: &str, at: &JsonPath) -> Result<bool, ReadError> {
    boolean(required(map, key, at)?, &at.key(key))
}

fn nullable_boolean_at(
    map: &Map<String, Value>,
    key: &str,
    at: &JsonPath,
) -> Result<Option<bool>, ReadError> {
    nullable_boolean(required(map, key, at)?, &at.key(key))
}

fn optional_string_at(
    map: &Map<String, Value>,
    key: &str,
    at: &JsonPath,
) -> Result<Option<String>, ReadError> {
    match map.get(key) {
        None => Ok(None),
        Some(value) => string(value.clone(), &at.key(key)).map(Some),
    }
}

fn optional_integer_at(
    map: &Map<String, Value>,
    key: &str,
    at: &JsonPath,
) -> Result<Option<i64>, ReadError> {
    match map.get(key) {
        None => Ok(None),
        Some(value) => integer(value.clone(), &at.key(key)).map(Some),
    }
}

fn required_list<T, F>(
    map: &Map<String, Value>,
    key: &str,
    at: &JsonPath,
    item: F,
) -> Result<Vec<T>, ReadError>
where
    F: Fn(Value, &JsonPath) -> Result<T, ReadError>,
{
    let value = required(map, key, at)?;
    list(value, &at.key(key), item)
}

fn nullable_list<T, F>(
    map: &Map<String, Value>,
    key: &str,
    at: &JsonPath,
    item: F,
) -> Result<Option<Vec<T>>, ReadError>
where
    F: Fn(Value, &JsonPath) -> Result<T, ReadError>,
{
    match required(map, key, at)? {
        Value::Null => Ok(None),
        value => list(value, &at.key(key), item).map(Some),
    }
}

fn nullable_object<T, F>(
    map: &Map<String, Value>,
    key: &str,
    at: &JsonPath,
    item: F,
) -> Result<Option<T>, ReadError>
where
    F: Fn(Value, &JsonPath) -> Result<T, ReadError>,
{
    match required(map, key, at)? {
        Value::Null => Ok(None),
        value => item(value, &at.key(key)).map(Some),
    }
}
