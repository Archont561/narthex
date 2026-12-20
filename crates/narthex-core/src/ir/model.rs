//! The shapes of an IR version 1 document, in the order the Python writer writes them.
//!
//! The document is the manifest: `json.dumps(document, indent=2, ensure_ascii=False)`
//! with one final newline. Field order here is that order, because `to_manifest`
//! walks these structs -- a field out of place is bytes out of place.

use serde_json::{Map, Value};

/// The one version this reader reads and this writer writes.
pub const IR_VERSION: u32 = 1;

/// A whole document: the version marker, the tree, and the model definitions when there are any.
#[derive(Debug, Clone, PartialEq)]
pub struct Document {
    pub ir: u32,
    pub node: Node,
    /// `$defs`, present when at least one return names a model. Root only.
    pub defs: Option<Map<String, Value>>,
}

/// A node of the tree: an app or a group, full or problems-only.
#[derive(Debug, Clone, PartialEq)]
pub struct Node {
    pub kind: String,
    pub name: String,
    /// The body every building node has; `None` for a document that does not build,
    /// which is its problems and nothing else.
    pub full: Option<Full>,
    pub problems: Vec<Problem>,
    /// `None` absent (a group), `Some(None)` present and null, `Some(Some)` the settings body.
    pub settings: Option<Option<Settings>>,
}

/// The body of a node that builds: everything between `name` and `problems`.
#[derive(Debug, Clone, PartialEq)]
pub struct Full {
    pub help: String,
    pub mcp: Option<bool>,
    pub hooks: Vec<Hook>,
    pub renderers: Vec<Renderer>,
    pub command: Option<Descriptor>,
    pub commands: Vec<Mount>,
    pub apps: Vec<Node>,
}

/// One entry of `commands`: the word as the user types it, and the declaration behind it.
#[derive(Debug, Clone, PartialEq)]
pub struct Mount {
    pub kind: String,
    pub name: String,
    pub command: Descriptor,
}

/// One declaration: a command's own description, its inputs, and what it asks for.
#[derive(Debug, Clone, PartialEq)]
pub struct Descriptor {
    pub kind: String,
    pub name: String,
    pub summary: String,
    pub description: String,
    pub returns: Return,
    pub mcp: Option<bool>,
    pub builtin: bool,
    pub context: bool,
    pub params: Vec<Input>,
    pub depends: Vec<Dependency>,
    pub module: Option<String>,
    pub qualname: Option<String>,
    /// Absent when the function cannot be located.
    pub file: Option<String>,
    pub line: Option<i64>,
    /// The declaration's own source, when the document asked for it.
    pub source: Option<String>,
    pub problems: Vec<Problem>,
}

/// One input of a command: a flag, a positional, or a plain parameter.
#[derive(Debug, Clone, PartialEq)]
pub struct Input {
    pub kind: String,
    pub name: String,
    pub r#type: String,
    pub positional: bool,
    /// Null for a positional.
    pub flag: Option<String>,
    pub required: bool,
    pub default: Value,
    pub choices: Option<Vec<Value>>,
    pub help: Option<String>,
    pub prompt: Option<String>,
    pub secret: bool,
    pub env: Option<String>,
    pub declared: String,
    pub variadic: bool,
}

/// What a command gives back: a type when there is one, and the models it names.
#[derive(Debug, Clone, PartialEq)]
pub struct Return {
    pub kind: String,
    pub r#type: Option<String>,
    pub qualnames: Vec<String>,
}

/// One parameter a handler asks the container to build.
#[derive(Debug, Clone, PartialEq)]
pub struct Dependency {
    pub kind: String,
    pub name: String,
    pub module: Option<String>,
    pub qualname: Option<String>,
    pub file: Option<String>,
    pub line: Option<i64>,
    pub returns: Return,
    pub use_cache: bool,
}

/// One hook: a function that runs before or after a command.
#[derive(Debug, Clone, PartialEq)]
pub struct Hook {
    pub kind: String,
    pub name: String,
    pub module: Option<String>,
    pub qualname: Option<String>,
    pub file: Option<String>,
    pub line: Option<i64>,
    pub source: Option<String>,
    pub returns: Return,
    pub when: String,
}

/// One renderer: how a returned model becomes text for a person.
#[derive(Debug, Clone, PartialEq)]
pub struct Renderer {
    pub kind: String,
    pub name: String,
    pub module: Option<String>,
    pub qualname: Option<String>,
    pub file: Option<String>,
    pub line: Option<i64>,
    pub source: Option<String>,
    pub returns: Return,
}

/// Something that stops the document from building, or a refusal the writer recorded.
#[derive(Debug, Clone, PartialEq)]
pub struct Problem {
    pub kind: String,
    pub path: Vec<String>,
    pub message: String,
    pub file: Option<String>,
    pub line: Option<i64>,
}

/// The settings of a root app: the model, the file format, and every setting it declares.
#[derive(Debug, Clone, PartialEq)]
pub struct Settings {
    pub kind: String,
    pub name: String,
    pub format: String,
    pub fields: Vec<Setting>,
}

/// One setting: its type, its default, and whether it is a secret.
#[derive(Debug, Clone, PartialEq)]
pub struct Setting {
    pub kind: String,
    pub name: String,
    pub r#type: String,
    pub default: Value,
    pub secret: bool,
    pub help: Option<String>,
}

fn string(text: &str) -> Value {
    Value::String(text.to_string())
}

fn nullable_string(text: &Option<String>) -> Value {
    match text {
        Some(text) => Value::String(text.to_string()),
        None => Value::Null,
    }
}

fn strings(items: &[String]) -> Value {
    let mut values = Vec::with_capacity(items.len());
    for item in items {
        values.push(string(item));
    }
    Value::Array(values)
}

fn array<T, F>(items: &[T], item: F) -> Value
where
    F: Fn(&T) -> Value,
{
    Value::Array(items.iter().map(item).collect())
}

impl Document {
    /// The manifest text: two-space JSON, one final newline, the bytes `narthex manifest` writes.
    pub fn to_manifest(&self) -> String {
        let mut text = serde_json::to_string_pretty(&self.to_value())
            .expect("a value is serialisable");
        text.push('\n');
        text
    }

    /// The document as JSON, keys in the order the Python writer writes them.
    pub fn to_value(&self) -> Value {
        let mut map = Map::new();
        map.insert("ir".to_string(), Value::from(self.ir));
        if let Value::Object(node) = self.node.to_value() {
            for (key, value) in node {
                map.insert(key, value);
            }
        }
        if let Some(defs) = &self.defs {
            map.insert("$defs".to_string(), Value::Object(defs.clone()));
        }
        Value::Object(map)
    }
}

impl Node {
    pub fn to_value(&self) -> Value {
        let mut map = Map::new();
        map.insert("kind".to_string(), string(&self.kind));
        map.insert("name".to_string(), string(&self.name));
        if let Some(full) = &self.full {
            map.insert("help".to_string(), string(&full.help));
            map.insert("mcp".to_string(), full.mcp.map_or(Value::Null, Value::Bool));
            map.insert("hooks".to_string(), array(&full.hooks, Hook::to_value));
            map.insert(
                "renderers".to_string(),
                array(&full.renderers, Renderer::to_value),
            );
            let command = match &full.command {
                Some(command) => command.to_value(),
                None => Value::Null,
            };
            map.insert("command".to_string(), command);
            map.insert(
                "commands".to_string(),
                array(&full.commands, Mount::to_value),
            );
            map.insert("apps".to_string(), array(&full.apps, Node::to_value));
        }
        map.insert(
            "problems".to_string(),
            array(&self.problems, Problem::to_value),
        );
        if let Some(settings) = &self.settings {
            let value = match settings {
                Some(settings) => settings.to_value(),
                None => Value::Null,
            };
            map.insert("settings".to_string(), value);
        }
        Value::Object(map)
    }
}

impl Mount {
    pub fn to_value(&self) -> Value {
        let mut map = Map::new();
        map.insert("kind".to_string(), string(&self.kind));
        map.insert("name".to_string(), string(&self.name));
        map.insert("command".to_string(), self.command.to_value());
        Value::Object(map)
    }
}

impl Descriptor {
    pub fn to_value(&self) -> Value {
        let mut map = Map::new();
        map.insert("kind".to_string(), string(&self.kind));
        map.insert("name".to_string(), string(&self.name));
        map.insert("summary".to_string(), string(&self.summary));
        map.insert("description".to_string(), string(&self.description));
        map.insert("returns".to_string(), self.returns.to_value());
        map.insert("mcp".to_string(), self.mcp.map_or(Value::Null, Value::Bool));
        map.insert("builtin".to_string(), Value::Bool(self.builtin));
        map.insert("context".to_string(), Value::Bool(self.context));
        map.insert("params".to_string(), array(&self.params, Input::to_value));
        map.insert(
            "depends".to_string(),
            array(&self.depends, Dependency::to_value),
        );
        map.insert("module".to_string(), nullable_string(&self.module));
        map.insert("qualname".to_string(), nullable_string(&self.qualname));
        if let Some(file) = &self.file {
            map.insert("file".to_string(), string(file));
        }
        if let Some(line) = self.line {
            map.insert("line".to_string(), Value::from(line));
        }
        if let Some(source) = &self.source {
            map.insert("source".to_string(), string(source));
        }
        map.insert(
            "problems".to_string(),
            array(&self.problems, Problem::to_value),
        );
        Value::Object(map)
    }
}

impl Input {
    pub fn to_value(&self) -> Value {
        let mut map = Map::new();
        map.insert("kind".to_string(), string(&self.kind));
        map.insert("name".to_string(), string(&self.name));
        map.insert("type".to_string(), string(&self.r#type));
        map.insert("positional".to_string(), Value::Bool(self.positional));
        map.insert("flag".to_string(), nullable_string(&self.flag));
        map.insert("required".to_string(), Value::Bool(self.required));
        map.insert("default".to_string(), self.default.clone());
        map.insert(
            "choices".to_string(),
            match &self.choices {
                Some(choices) => array(choices, |choice| choice.clone()),
                None => Value::Null,
            },
        );
        map.insert("help".to_string(), nullable_string(&self.help));
        map.insert("prompt".to_string(), nullable_string(&self.prompt));
        map.insert("secret".to_string(), Value::Bool(self.secret));
        map.insert("env".to_string(), nullable_string(&self.env));
        map.insert("declared".to_string(), string(&self.declared));
        map.insert("variadic".to_string(), Value::Bool(self.variadic));
        Value::Object(map)
    }
}

impl Return {
    pub fn to_value(&self) -> Value {
        let mut map = Map::new();
        map.insert("kind".to_string(), string(&self.kind));
        map.insert("type".to_string(), nullable_string(&self.r#type));
        map.insert("qualnames".to_string(), strings(&self.qualnames));
        Value::Object(map)
    }
}

impl Dependency {
    pub fn to_value(&self) -> Value {
        let mut map = Map::new();
        map.insert("kind".to_string(), string(&self.kind));
        map.insert("name".to_string(), string(&self.name));
        map.insert("module".to_string(), nullable_string(&self.module));
        map.insert("qualname".to_string(), nullable_string(&self.qualname));
        if let Some(file) = &self.file {
            map.insert("file".to_string(), string(file));
        }
        if let Some(line) = self.line {
            map.insert("line".to_string(), Value::from(line));
        }
        map.insert("returns".to_string(), self.returns.to_value());
        map.insert("use_cache".to_string(), Value::Bool(self.use_cache));
        Value::Object(map)
    }
}

impl Hook {
    pub fn to_value(&self) -> Value {
        let mut map = Map::new();
        map.insert("kind".to_string(), string(&self.kind));
        map.insert("name".to_string(), string(&self.name));
        map.insert("module".to_string(), nullable_string(&self.module));
        map.insert("qualname".to_string(), nullable_string(&self.qualname));
        if let Some(file) = &self.file {
            map.insert("file".to_string(), string(file));
        }
        if let Some(line) = self.line {
            map.insert("line".to_string(), Value::from(line));
        }
        if let Some(source) = &self.source {
            map.insert("source".to_string(), string(source));
        }
        map.insert("returns".to_string(), self.returns.to_value());
        map.insert("when".to_string(), string(&self.when));
        Value::Object(map)
    }
}

impl Renderer {
    pub fn to_value(&self) -> Value {
        let mut map = Map::new();
        map.insert("kind".to_string(), string(&self.kind));
        map.insert("name".to_string(), string(&self.name));
        map.insert("module".to_string(), nullable_string(&self.module));
        map.insert("qualname".to_string(), nullable_string(&self.qualname));
        if let Some(file) = &self.file {
            map.insert("file".to_string(), string(file));
        }
        if let Some(line) = self.line {
            map.insert("line".to_string(), Value::from(line));
        }
        if let Some(source) = &self.source {
            map.insert("source".to_string(), string(source));
        }
        map.insert("returns".to_string(), self.returns.to_value());
        Value::Object(map)
    }
}

impl Problem {
    pub fn to_value(&self) -> Value {
        let mut map = Map::new();
        map.insert("kind".to_string(), string(&self.kind));
        map.insert("path".to_string(), strings(&self.path));
        map.insert("message".to_string(), string(&self.message));
        if let Some(file) = &self.file {
            map.insert("file".to_string(), string(file));
        }
        if let Some(line) = self.line {
            map.insert("line".to_string(), Value::from(line));
        }
        Value::Object(map)
    }
}

impl Settings {
    pub fn to_value(&self) -> Value {
        let mut map = Map::new();
        map.insert("kind".to_string(), string(&self.kind));
        map.insert("name".to_string(), string(&self.name));
        map.insert("format".to_string(), string(&self.format));
        map.insert("fields".to_string(), array(&self.fields, Setting::to_value));
        Value::Object(map)
    }
}

impl Setting {
    pub fn to_value(&self) -> Value {
        let mut map = Map::new();
        map.insert("kind".to_string(), string(&self.kind));
        map.insert("name".to_string(), string(&self.name));
        map.insert("type".to_string(), string(&self.r#type));
        map.insert("default".to_string(), self.default.clone());
        map.insert("secret".to_string(), Value::Bool(self.secret));
        map.insert("help".to_string(), nullable_string(&self.help));
        Value::Object(map)
    }
}
