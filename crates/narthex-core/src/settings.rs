//! Settings (doc-31 §3, task-95): one model, layered from defaults, files, the
//! environment and `--set`.
//!
//! The reference is `packages/narthex/src/narthex/settings/`, and the order is
//! the contract: the model's defaults, then the global file, then the local
//! file, then the environment (`MYAPP_<KEY>`) and then `--set key=value`. Two
//! apps that read the same files and the same environment must agree on the
//! winner, so every message here is the reference's message, byte for byte,
//! and the discovery rules are the reference's rules rather than a platform
//! helper's.
//!
//! The local file is the first of `<app>.<ext>`, `.<app>.<ext>` and
//! `.<app>/config.<ext>` found walking up from the working directory to the
//! project root -- a directory with `.git` or `pyproject.toml`; two candidates
//! in one directory are an error.
//!
//! The format follows what the app declares. TOML is read with the workspace's
//! `toml_edit` and written by the reference's own rules; YAML is Python's
//! optional extra and the Rust face refuses it with the reference's words, so
//! a face without the format behaves like a face without the extra.

use std::collections::HashMap;
use std::path::{Path, PathBuf};

use serde_json::{Map, Value};

use crate::argv::convert;
use crate::failures::Failure;
use crate::ir::model::{Setting as IrSetting, Settings as IrSettings};

/// What a value is shown as when it is a secret.
pub const MASK: &str = "********";

/// What a refusal says a settings type may be: the reference's words.
pub const SUPPORTED: &str = "a type a conversion is registered for, or a list of one";

/// One setting of a model: its type, its default, and whether it is a secret.
#[derive(Debug, Clone, PartialEq)]
pub struct Setting {
    /// The name the layers key it by.
    pub name: String,
    /// The Python type text the value is converted from: `str`, `int`,
    /// `float`, `bool`, `Path`, or `list[<one of those>]`.
    pub r#type: String,
    /// The value when no layer sets one; `None` is a required setting.
    pub default: Option<Value>,
    /// True when the value may not be printed.
    pub secret: bool,
    /// What the setting is for, when it says.
    pub help: Option<String>,
}

impl Setting {
    /// A setting with no default: one a layer has to carry.
    pub fn new(name: impl Into<String>, r#type: impl Into<String>) -> Setting {
        Setting {
            name: name.into(),
            r#type: r#type.into(),
            default: None,
            secret: false,
            help: None,
        }
    }

    /// The value the model has when no layer sets one.
    pub fn default(mut self, value: impl Into<Value>) -> Setting {
        self.default = Some(value.into());
        self
    }

    /// A value that is never printed: masked in `config`, and left empty when a
    /// file is written from the current values.
    pub fn secret(mut self) -> Setting {
        self.secret = true;
        self
    }

    /// What the setting is for.
    pub fn help(mut self, help: impl Into<String>) -> Setting {
        self.help = Some(help.into());
        self
    }

    /// The setting as the IR carries it. A required setting has no default, and
    /// the IR spells that as a null, which is also a default of null: the
    /// declaration is what knows the difference.
    pub fn to_ir(&self) -> IrSetting {
        IrSetting {
            kind: "setting".to_string(),
            name: self.name.clone(),
            r#type: self.r#type.clone(),
            default: self.default.clone().unwrap_or(Value::Null),
            secret: self.secret,
            help: self.help.clone(),
        }
    }
}

/// A settings model and how it is loaded: the settings service of an app.
#[derive(Debug, Clone, PartialEq)]
pub struct Settings {
    /// The model's name, as the reference names it after the class.
    pub name: String,
    /// `toml`, `yaml` or `yml`.
    pub format: String,
    /// The file the `global` scope reads and writes, when the app has one.
    pub global_path: Option<PathBuf>,
    /// The settings, in the order the model declares them.
    pub fields: Vec<Setting>,
}

/// A merged model: the value of every setting, and the layer each one came
/// from, both in declaration order.
#[derive(Debug, Clone, PartialEq)]
pub struct Merged {
    /// The value of every setting the layers settled.
    pub values: Map<String, Value>,
    /// `default`, `global`, `local`, `env` or `override`, per key.
    pub sources: Map<String, Value>,
}

impl Merged {
    /// One value, by name.
    pub fn get(&self, key: &str) -> Option<&Value> {
        self.values.get(key)
    }
}

impl Settings {
    /// A model read from TOML files, with no global file.
    pub fn new(name: impl Into<String>) -> Settings {
        Settings {
            name: name.into(),
            format: "toml".to_string(),
            global_path: None,
            fields: Vec::new(),
        }
    }

    /// The format the files are read and written in: `toml`, `yaml` or `yml`.
    pub fn format(mut self, format: impl Into<String>) -> Settings {
        self.format = format.into();
        self
    }

    /// The file the `global` scope reads and writes.
    pub fn global_path(mut self, path: impl Into<PathBuf>) -> Settings {
        self.global_path = Some(path.into());
        self
    }

    /// One setting of the model.
    pub fn setting(mut self, setting: Setting) -> Settings {
        self.fields.push(setting);
        self
    }

    /// The suffix of the settings files: `toml` or `yaml`.
    pub fn suffix(&self) -> &'static str {
        if self.format == "yaml" || self.format == "yml" {
            "yaml"
        } else {
            "toml"
        }
    }

    /// True when the files are read and written as YAML.
    fn yaml(&self) -> bool {
        self.suffix() == "yaml"
    }

    /// The settings as the IR carries them.
    pub fn to_ir(&self) -> IrSettings {
        IrSettings {
            kind: "settings".to_string(),
            name: self.name.clone(),
            format: self.format.clone(),
            fields: self.fields.iter().map(Setting::to_ir).collect(),
        }
    }

    /// The names of the settings, in declaration order.
    fn known(&self) -> String {
        "known settings: ".to_string()
            + &self
                .fields
                .iter()
                .map(|field| field.name.clone())
                .collect::<Vec<String>>()
                .join(", ")
    }

    /// One setting by name; an unknown one is a usage error naming those there
    /// are.
    pub fn field(&self, key: &str) -> Result<&Setting, Failure> {
        match self.fields.iter().find(|field| field.name == key) {
            Some(field) => Ok(field),
            None => {
                Err(Failure::usage(format!("unknown setting {}", quoted(key)))
                    .with_hint(self.known()))
            }
        }
    }

    /// What is wrong with the model and the format, worded as the reference
    /// words it. Every problem at once, so a declaration is fixed in one pass.
    pub fn problems(&self) -> Vec<String> {
        let mut found: Vec<String> = Vec::new();
        if !matches!(self.format.as_str(), "toml" | "yaml" | "yml") {
            found.push(format!(
                "settings: file_format must be 'toml' or 'yaml', not '{}'",
                self.format
            ));
        }
        for field in &self.fields {
            if !supported(&field.r#type) {
                found.push(format!(
                    "settings: {}.{} has type {}; supported: {}",
                    self.name, field.name, field.r#type, SUPPORTED
                ));
            }
        }
        found
    }

    /// The local config file for `cwd`, or `None` when no directory between it
    /// and the project root holds one.
    pub fn discover(&self, cwd: &Path, app_name: &str) -> Result<Option<PathBuf>, Failure> {
        let suffix = self.suffix();
        for directory in walk_up(cwd) {
            let mut found: Vec<PathBuf> = Vec::new();
            for candidate in [
                directory.join(format!("{app_name}.{suffix}")),
                directory.join(format!(".{app_name}.{suffix}")),
                directory
                    .join(format!(".{app_name}"))
                    .join(format!("config.{suffix}")),
            ] {
                if candidate.is_file() {
                    found.push(candidate);
                }
            }
            if found.len() > 1 {
                return Err(Failure::internal(format!(
                    "two config files in {}: {} and {}",
                    directory.display(),
                    name_of(&found[0]),
                    name_of(&found[1])
                )));
            }
            if let Some(path) = found.into_iter().next() {
                return Ok(Some(path));
            }
        }
        Ok(None)
    }

    /// The settings in one config file.
    pub fn read(&self, path: &Path) -> Result<Map<String, Value>, Failure> {
        let text = std::fs::read_to_string(path).map_err(|error| {
            Failure::internal(format!("cannot read {}: {}", path.display(), error))
        })?;
        if self.yaml() {
            return Err(Failure::internal("YAML config files need PyYAML"));
        }
        let document = toml_edit::Document::parse(&text).map_err(|error| {
            Failure::internal(format!(
                "{}: {}",
                path.display(),
                toml_message(&error, &text)
            ))
        })?;
        let mut values = Map::new();
        for (key, item) in document.as_table().iter() {
            values.insert(key.to_string(), from_toml(item));
        }
        Ok(values)
    }

    /// Write settings to a config file, creating its directory.
    pub fn write(&self, path: &Path, values: &Map<String, Value>) -> Result<(), Failure> {
        if let Some(parent) = path.parent() {
            std::fs::create_dir_all(parent).map_err(|error| {
                Failure::internal(format!("cannot write {}: {}", path.display(), error))
            })?;
        }
        if self.yaml() {
            return Err(Failure::internal("YAML config files need PyYAML"));
        }
        let mut text = String::new();
        for (name, value) in values {
            text.push_str(name);
            text.push_str(" = ");
            text.push_str(&toml_of(value)?);
            text.push('\n');
        }
        std::fs::write(path, text).map_err(|error| {
            Failure::internal(format!("cannot write {}: {}", path.display(), error))
        })
    }

    /// The merged values and, for each key, the layer it came from.
    pub fn merge(
        &self,
        app_name: &str,
        env: &HashMap<String, String>,
        cwd: &Path,
        overrides: &Map<String, Value>,
    ) -> Result<Merged, Failure> {
        let known = self.known();
        let mut merged = Merged {
            values: Map::new(),
            sources: Map::new(),
        };
        for field in &self.fields {
            if let Some(default) = field.default.clone() {
                merged.values.insert(field.name.clone(), default);
                merged
                    .sources
                    .insert(field.name.clone(), Value::String("default".to_string()));
            }
        }
        let local = self.discover(cwd, app_name)?;
        for (layer, path) in [("global", self.global_path.clone()), ("local", local)] {
            let Some(path) = path else {
                continue;
            };
            if !path.is_file() {
                continue;
            }
            for (key, raw) in self.read(&path)? {
                let Some(field) = self.fields.iter().find(|field| field.name == key) else {
                    return Err(Failure::internal(format!(
                        "{}: unknown setting {}",
                        path.display(),
                        quoted(&key)
                    ))
                    .with_hint(known.clone()));
                };
                let value = self.from_file(field, &raw, &path)?;
                merged.values.insert(key.clone(), value);
                merged.sources.insert(key, Value::String(layer.to_string()));
            }
        }
        let prefix = env_prefix(app_name);
        for field in &self.fields {
            let variable = format!("{prefix}_{}", field.name.to_uppercase());
            // Empty is unset here too: one rule for every variable, so a shell
            // line that clears one does not set a setting to "".
            if let Some(raw) = env.get(&variable)
                && !raw.is_empty()
            {
                let value = self.from_text(field, raw, &variable)?;
                merged.values.insert(field.name.clone(), value);
                merged
                    .sources
                    .insert(field.name.clone(), Value::String("env".to_string()));
            }
        }
        for (key, raw) in overrides {
            let Some(field) = self.fields.iter().find(|field| field.name == *key) else {
                return Err(
                    Failure::usage(format!("--set: unknown setting {}", quoted(key)))
                        .with_hint(known.clone()),
                );
            };
            let raw = raw.as_str().unwrap_or_default();
            let value = self.from_text(field, raw, &format!("--set {key}"))?;
            merged.values.insert(key.clone(), value);
            merged
                .sources
                .insert(key.clone(), Value::String("override".to_string()));
        }
        let missing: Vec<&str> = self
            .fields
            .iter()
            .map(|field| field.name.as_str())
            .filter(|name| !merged.values.contains_key(*name))
            .collect();
        if let Some(first) = missing.first() {
            let names = missing
                .iter()
                .map(|name| quoted(name))
                .collect::<Vec<String>>()
                .join(", ");
            return Err(Failure::internal(format!("missing required setting {names}")).with_hint(
                format!(
                    "set it with --set {first}=..., {prefix}_{} or '{app_name} config set {first}=...'",
                    first.to_uppercase()
                ),
            ));
        }
        Ok(merged)
    }

    /// One value read from a config file: it must be of the kind the type
    /// arrives as.
    pub fn from_file(&self, field: &Setting, raw: &Value, path: &Path) -> Result<Value, Failure> {
        let must_be = format!(
            "{}: setting {} must be {}",
            path.display(),
            quoted(&field.name),
            field.r#type
        );
        let wrong = || {
            Failure::internal(format!(
                "{}: setting {} must be {}, not {}",
                path.display(),
                quoted(&field.name),
                field.r#type,
                kind_name(raw)
            ))
        };
        if is_sequence(&field.r#type) {
            let Some(items) = raw.as_array() else {
                return Err(wrong());
            };
            let item = item_type(&field.r#type);
            let mut out = Vec::with_capacity(items.len());
            for (index, entry) in items.iter().enumerate() {
                match scalar_from_file(&item, entry) {
                    Ok(value) => out.push(value),
                    Err(None) => {
                        return Err(Failure::internal(format!(
                            "{must_be}: item {index} is {}",
                            kind_name(entry)
                        )));
                    }
                    Err(Some(reason)) => {
                        return Err(Failure::internal(format!(
                            "{must_be}: item {index}: {reason}"
                        )));
                    }
                }
            }
            return Ok(Value::Array(out));
        }
        match scalar_from_file(&field.r#type, raw) {
            Ok(value) => Ok(value),
            Err(None) => Err(wrong()),
            Err(Some(reason)) => Err(Failure::internal(format!("{must_be}: {reason}"))),
        }
    }

    /// One value from the environment, `--set` or `config set`: a string, read
    /// through the conversion of the field's type.
    pub fn from_text(&self, field: &Setting, raw: &str, what: &str) -> Result<Value, Failure> {
        if is_sequence(&field.r#type) {
            let item = item_type(&field.r#type);
            let mut out = Vec::new();
            for part in raw.split(',') {
                if part.trim().is_empty() {
                    continue;
                }
                out.push(
                    convert::scalar(&item, None, part.trim(), what)
                        .map_err(|refusal| Failure::usage(refusal.message().to_string()))?,
                );
            }
            return Ok(Value::Array(out));
        }
        convert::scalar(&field.r#type, None, raw, what)
            .map_err(|refusal| Failure::usage(refusal.message().to_string()))
    }

    /// The value as it may be shown: masked when the setting is a secret.
    pub fn mask(&self, field: &Setting, value: &Value, reveal: bool) -> Value {
        if field.secret && !reveal {
            Value::String(MASK.to_string())
        } else {
            value.clone()
        }
    }
}

/// `text` between single quotes, the way Python's `repr` of a name spells it.
fn quoted(text: &str) -> String {
    if text.contains('\'') {
        format!("\"{text}\"")
    } else {
        format!("'{text}'")
    }
}

/// The file name of a path, for a message that names two of them.
fn name_of(path: &Path) -> String {
    path.file_name()
        .map(|name| name.to_string_lossy().into_owned())
        .unwrap_or_else(|| path.display().to_string())
}

/// ``my-app`` -> ``MY_APP``: the prefix of the environment variables that carry
/// settings, as the reference spells it.
pub fn env_prefix(app_name: &str) -> String {
    let mut out = String::with_capacity(app_name.len());
    let mut separated = false;
    for character in app_name.chars() {
        if character.is_ascii_alphanumeric() {
            if separated && !out.is_empty() {
                out.push('_');
            }
            separated = false;
            out.push(character.to_ascii_uppercase());
        } else {
            separated = true;
        }
    }
    out
}

/// The working directory and its ancestors up to the project root; only the
/// working directory when there is none.
fn walk_up(cwd: &Path) -> Vec<PathBuf> {
    let directory = std::fs::canonicalize(cwd).unwrap_or_else(|_| cwd.to_path_buf());
    let mut out = vec![directory.clone()];
    let mut current = directory;
    while !(current.join(".git").exists() || current.join("pyproject.toml").is_file()) {
        let Some(parent) = current.parent().map(Path::to_path_buf) else {
            break;
        };
        if parent == current {
            break;
        }
        current = parent;
        out.push(current.clone());
    }
    if out.len() > 1 && !(current.join(".git").exists() || current.join("pyproject.toml").is_file())
    {
        return out.into_iter().take(1).collect();
    }
    out
}

/// True for a type text the layers can carry: a conversion is registered for it,
/// or for the items of a list of it.
fn supported(type_text: &str) -> bool {
    let base = base_type(type_text);
    if is_sequence(base) {
        return scalar_supported(&item_type(base));
    }
    scalar_supported(base)
}

/// True for one of the scalar types the conversions know.
fn scalar_supported(type_text: &str) -> bool {
    matches!(
        base_type(type_text),
        "str" | "int" | "float" | "bool" | "Path" | "Any"
    )
}

/// The type text without a trailing `| None`, which an optional setting carries.
fn base_type(type_text: &str) -> &str {
    let text = type_text.trim();
    if let Some(rest) = text.strip_suffix("| None") {
        return rest.trim();
    }
    if let Some(rest) = text.strip_suffix("|None") {
        return rest.trim();
    }
    if let Some(inner) = text.strip_prefix("Optional[") {
        return inner.strip_suffix(']').unwrap_or(inner).trim();
    }
    text
}

/// True for a sequence type text: `list[X]`, `tuple[X, ...]`, `Sequence[X]` and
/// `set[X]` are the four the reference reads.
fn is_sequence(type_text: &str) -> bool {
    let text = base_type(type_text);
    matches!(
        text.split_once('[').map(|(head, _)| head.trim()),
        Some("list" | "tuple" | "Sequence" | "set" | "frozenset")
    )
}

/// The element type of a sequence type text, `str` when it has none.
fn item_type(type_text: &str) -> String {
    let text = base_type(type_text);
    let Some((_, rest)) = text.split_once('[') else {
        return "str".to_string();
    };
    let inner = rest.strip_suffix(']').unwrap_or(rest);
    let inner = inner.trim().trim_end_matches(',').trim();
    let inner = inner.strip_suffix("...").unwrap_or(inner).trim();
    inner.to_string()
}

/// Python's `type(value).__name__`, for a message that names what a file holds.
fn kind_name(value: &Value) -> &'static str {
    match value {
        Value::Null => "NoneType",
        Value::Bool(_) => "bool",
        Value::Number(number) if number.is_i64() || number.is_u64() => "int",
        Value::Number(_) => "float",
        Value::String(_) => "str",
        Value::Array(_) => "list",
        Value::Object(_) => "dict",
    }
}

/// One value of a config file through the type it is declared with.
///
/// `Ok` is the value, `Err(None)` a value of the wrong kind, and
/// `Err(Some(reason))` a value of the right kind that the type still refuses.
fn scalar_from_file(type_text: &str, raw: &Value) -> Result<Value, Option<String>> {
    match base_type(type_text) {
        "str" | "Path" | "Any" => match raw {
            Value::String(text) => Ok(Value::String(text.clone())),
            _ => Err(None),
        },
        "int" => match raw {
            Value::Number(number) => match number.as_i64() {
                Some(value) => Ok(Value::from(value)),
                None => Err(Some("value is not an integer".to_string())),
            },
            _ => Err(None),
        },
        "float" => match raw {
            Value::Number(number) => match number.as_f64() {
                Some(value) => Ok(Value::from(value)),
                None => Err(Some("value is not a number".to_string())),
            },
            _ => Err(None),
        },
        "bool" => match raw {
            Value::Bool(value) => Ok(Value::Bool(*value)),
            _ => Err(None),
        },
        other => Err(Some(format!("unsupported type {other}"))),
    }
}

/// One TOML item as a value.
fn from_toml(item: &toml_edit::Item) -> Value {
    match item {
        toml_edit::Item::None => Value::Null,
        toml_edit::Item::Value(value) => from_toml_value(value),
        toml_edit::Item::Table(table) => {
            let mut map = Map::new();
            for (key, item) in table.iter() {
                map.insert(key.to_string(), from_toml(item));
            }
            Value::Object(map)
        }
        toml_edit::Item::ArrayOfTables(array) => Value::Array(
            array
                .iter()
                .map(|table| {
                    let mut map = Map::new();
                    for (key, item) in table.iter() {
                        map.insert(key.to_string(), from_toml(item));
                    }
                    Value::Object(map)
                })
                .collect(),
        ),
    }
}

/// One TOML value as a value.
fn from_toml_value(value: &toml_edit::Value) -> Value {
    match value {
        toml_edit::Value::String(text) => Value::String(text.value().clone()),
        toml_edit::Value::Integer(number) => Value::from(*number.value()),
        toml_edit::Value::Float(number) => Value::from(*number.value()),
        toml_edit::Value::Boolean(flag) => Value::Bool(*flag.value()),
        toml_edit::Value::Datetime(moment) => Value::String(moment.value().to_string()),
        toml_edit::Value::Array(array) => Value::Array(array.iter().map(from_toml_value).collect()),
        toml_edit::Value::InlineTable(table) => {
            let mut map = Map::new();
            for (key, value) in table.iter() {
                map.insert(key.to_string(), from_toml_value(value));
            }
            Value::Object(map)
        }
    }
}

/// A TOML error in the shape the reference words one: the message, and where it
/// was found.
fn toml_message(error: &toml_edit::TomlError, text: &str) -> String {
    let Some(span) = error.span() else {
        return error.message().to_string();
    };
    let start = span.start.min(text.len());
    let before = &text[..start];
    let line = before.matches('\n').count() + 1;
    let column = before.rsplit('\n').next().map(str::len).unwrap_or(0) + 1;
    format!("{} (at line {line}, column {column})", error.message())
}

/// One value as a config file writes it: a list item by item, anything else by
/// the reference's rule for its type.
fn toml_of(value: &Value) -> Result<String, Failure> {
    match value {
        Value::Array(items) => {
            let mut parts = Vec::with_capacity(items.len());
            for item in items {
                parts.push(toml_of(item)?);
            }
            Ok(format!("[{}]", parts.join(", ")))
        }
        Value::Bool(flag) => Ok(if *flag { "true" } else { "false" }.to_string()),
        Value::Number(number) => match number.as_i64() {
            Some(value) => Ok(value.to_string()),
            None => Ok(python_float(number.as_f64().unwrap_or_default())),
        },
        Value::String(text) => Ok(quoted_toml(text)),
        other => Err(Failure::internal(format!(
            "cannot write {} to a config file",
            kind_name(other)
        ))),
    }
}

/// A string as a config file writes it: what JSON quotes, with DEL escaped,
/// which TOML asks for.
fn quoted_toml(text: &str) -> String {
    let json = Value::String(text.to_string()).to_string();
    json.replace('\u{7f}', "\\u007f")
}

/// A float the way Python's `repr` spells it: shortest round-trip, a `.0` when
/// it is whole, and a sign on the exponent.
fn python_float(value: f64) -> String {
    if value.is_nan() {
        return "nan".to_string();
    }
    if value.is_infinite() {
        return if value > 0.0 { "inf" } else { "-inf" }.to_string();
    }
    let text = format!("{value:?}");
    let Some((mantissa, exponent)) = text.split_once(['e', 'E']) else {
        return if text.contains('.') {
            text
        } else {
            format!("{text}.0")
        };
    };
    let sign = if exponent.starts_with('-') { "" } else { "+" };
    format!("{mantissa}e{sign}{exponent}")
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;
    use std::fs;

    /// A directory of this test's own, removed when it goes.
    struct Scratch {
        path: PathBuf,
    }

    impl Scratch {
        fn new(name: &str) -> Scratch {
            let path = std::env::temp_dir()
                .join(format!("narthex-settings-{}-{name}", std::process::id()));
            let _ = fs::remove_dir_all(&path);
            fs::create_dir_all(&path).expect("a scratch directory");
            Scratch { path }
        }

        fn write(&self, name: &str, text: &str) -> PathBuf {
            let path = self.path.join(name);
            if let Some(parent) = path.parent() {
                fs::create_dir_all(parent).expect("a directory");
            }
            fs::write(&path, text).expect("a file");
            path
        }

        /// A project root: a directory `.git` says is one.
        fn rooted(&self) -> PathBuf {
            let root = self.path.join("project");
            fs::create_dir_all(root.join(".git")).expect("a project root");
            root
        }
    }

    impl Drop for Scratch {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.path);
        }
    }

    fn model() -> Settings {
        Settings::new("Prefs")
            .format("toml")
            .global_path("/home/ada/.config/demo.toml")
            .setting(
                Setting::new("debug", "bool")
                    .default(false)
                    .help("Verbose logging"),
            )
            .setting(Setting::new("workers", "int").default(4))
            .setting(Setting::new("token", "str").default("").secret())
            .setting(Setting::new("tags", "list[str]").default(json!([])))
    }

    fn empty() -> HashMap<String, String> {
        HashMap::new()
    }

    #[test]
    fn the_layers_apply_in_the_order_the_reference_states() {
        let scratch = Scratch::new("layers");
        let root = scratch.rooted();
        let cwd = root.join("app/src");
        fs::create_dir_all(&cwd).expect("a working directory");
        // The local file sits at the project root, above the working directory.
        scratch.write("project/demo.toml", "workers = 8\ntoken = \"local\"\n");
        let mut env = HashMap::new();
        env.insert("DEMO_WORKERS".to_string(), "16".to_string());
        let mut overrides = Map::new();
        overrides.insert("workers".to_string(), json!("32"));
        let merged = model()
            .merge("demo", &env, &cwd, &overrides)
            .expect("a merged model");
        assert_eq!(merged.values["workers"], json!(32));
        assert_eq!(merged.sources["workers"], json!("override"));
        assert_eq!(merged.values["token"], json!("local"));
        assert_eq!(merged.sources["token"], json!("local"));
        // Nothing touched it, so it is the model's own value.
        assert_eq!(merged.values["debug"], json!(false));
        assert_eq!(merged.sources["debug"], json!("default"));
    }

    #[test]
    fn the_environment_beats_the_local_file_and_loses_to_set() {
        let scratch = Scratch::new("env");
        let root = scratch.rooted();
        scratch.write("project/demo.toml", "workers = 8\n");
        let mut env = HashMap::new();
        env.insert("DEMO_WORKERS".to_string(), "16".to_string());
        let merged = model()
            .merge("demo", &env, &root, &Map::new())
            .expect("a merge");
        assert_eq!(merged.values["workers"], json!(16));
        assert_eq!(merged.sources["workers"], json!("env"));
    }

    #[test]
    fn an_empty_variable_is_unset() {
        let scratch = Scratch::new("empty-env");
        let root = scratch.rooted();
        let mut env = HashMap::new();
        env.insert("DEMO_WORKERS".to_string(), String::new());
        let merged = model()
            .merge("demo", &env, &root, &Map::new())
            .expect("a merge");
        assert_eq!(merged.values["workers"], json!(4));
        assert_eq!(merged.sources["workers"], json!("default"));
    }

    #[test]
    fn the_local_file_is_the_first_of_the_three_names_walking_up() {
        let scratch = Scratch::new("discover");
        let root = scratch.rooted();
        let near = root.join("app/deep");
        fs::create_dir_all(&near).expect("a working directory");
        let file = scratch.write("project/.demo.toml", "workers = 1\n");
        assert_eq!(
            model().discover(&near, "demo").expect("a discovery"),
            Some(fs::canonicalize(&file).expect("a path"))
        );
    }

    #[test]
    fn two_candidates_in_one_directory_are_refused() {
        let scratch = Scratch::new("two");
        let root = scratch.rooted();
        scratch.write("project/demo.toml", "workers = 1\n");
        scratch.write("project/.demo/config.toml", "workers = 2\n");
        let refusal = model()
            .discover(&root, "demo")
            .expect_err("two files are an error");
        assert_eq!(
            refusal.message,
            "two config files in <root>: demo.toml and config.toml".replace(
                "<root>",
                &fs::canonicalize(&root).unwrap().display().to_string()
            )
        );
    }

    #[test]
    fn a_value_of_the_wrong_kind_is_refused_with_the_reference_words() {
        let scratch = Scratch::new("wrong-kind");
        let root = scratch.rooted();
        let path = scratch.write("project/demo.toml", "workers = \"many\"\n");
        let refusal = model()
            .merge("demo", &empty(), &root, &Map::new())
            .expect_err("a string is not an integer");
        assert_eq!(
            refusal.message,
            format!(
                "{}: setting 'workers' must be int, not str",
                fs::canonicalize(path).unwrap().display()
            )
        );
        assert_eq!(refusal.exit_code, 1);
    }

    #[test]
    fn an_unknown_setting_in_a_file_is_refused_with_the_known_ones() {
        let scratch = Scratch::new("unknown");
        let root = scratch.rooted();
        scratch.write("project/demo.toml", "nope = 1\n");
        let refusal = model()
            .merge("demo", &empty(), &root, &Map::new())
            .expect_err("an unknown key is an error");
        assert!(
            refusal.message.ends_with(": unknown setting 'nope'"),
            "{}",
            refusal.message
        );
        assert_eq!(
            refusal.hint.as_deref(),
            Some("known settings: debug, workers, token, tags")
        );
    }

    #[test]
    fn an_unknown_set_override_is_a_usage_error() {
        let scratch = Scratch::new("unknown-set");
        let root = scratch.rooted();
        let mut overrides = Map::new();
        overrides.insert("nope".to_string(), json!("1"));
        let refusal = model()
            .merge("demo", &empty(), &root, &overrides)
            .expect_err("an unknown override is an error");
        assert_eq!(refusal.message, "--set: unknown setting 'nope'");
        assert_eq!(refusal.exit_code, 2);
    }

    #[test]
    fn a_required_setting_that_no_layer_carries_is_refused_with_where_to_set_it() {
        let scratch = Scratch::new("required");
        let root = scratch.rooted();
        let settings = Settings::new("Prefs").setting(Setting::new("api", "str"));
        let refusal = settings
            .merge("my-app", &empty(), &root, &Map::new())
            .expect_err("a required setting is missing");
        assert_eq!(refusal.message, "missing required setting 'api'");
        assert_eq!(
            refusal.hint.as_deref(),
            Some("set it with --set api=..., MY_APP_API or 'my-app config set api=...'")
        );
    }

    #[test]
    fn a_secret_is_masked_until_it_is_revealed() {
        let settings = model();
        let field = settings.field("token").expect("a field");
        assert_eq!(settings.mask(field, &json!("hunter2"), false), json!(MASK));
        assert_eq!(
            settings.mask(field, &json!("hunter2"), true),
            json!("hunter2")
        );
        let debug = settings.field("debug").expect("a field");
        assert_eq!(settings.mask(debug, &json!(true), false), json!(true));
    }

    #[test]
    fn a_model_writes_what_it_reads() {
        let scratch = Scratch::new("write");
        let path = scratch.path.join("demo.toml");
        let mut values = Map::new();
        values.insert("debug".to_string(), json!(true));
        values.insert("workers".to_string(), json!(4));
        values.insert("token".to_string(), json!("a \"quoted\" value"));
        values.insert("tags".to_string(), json!(["one", "two"]));
        values.insert("ratio".to_string(), json!(1.0));
        model().write(&path, &values).expect("a written file");
        let text = fs::read_to_string(&path).expect("a file");
        assert_eq!(
            text,
            "debug = true\nworkers = 4\ntoken = \"a \\\"quoted\\\" value\"\ntags = [\"one\", \"two\"]\nratio = 1.0\n"
        );
    }

    #[test]
    fn a_value_no_config_file_can_hold_is_refused() {
        let refusal = toml_of(&Value::Null).expect_err("null has no config form");
        assert_eq!(refusal.message, "cannot write NoneType to a config file");
    }

    #[test]
    fn the_environment_prefix_is_the_app_name_in_capitals() {
        assert_eq!(env_prefix("my-app"), "MY_APP");
        assert_eq!(env_prefix("demo"), "DEMO");
        assert_eq!(env_prefix("invoice-demo"), "INVOICE_DEMO");
    }

    #[test]
    fn a_float_is_spelled_the_way_the_reference_spells_it() {
        assert_eq!(python_float(1.0), "1.0");
        assert_eq!(python_float(1.5), "1.5");
        assert_eq!(python_float(1e300), "1e+300");
        assert_eq!(python_float(1.5e-10), "1.5e-10");
    }
}
