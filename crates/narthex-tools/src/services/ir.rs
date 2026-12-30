//! Pure projections of a validated contract-1 IR document.
//!
//! These services deliberately read the document, not a live application. The
//! same records therefore drive `commands`, `routes`, `deps`, `docs`,
//! `explain`, generated clients and the native checker.

use std::collections::HashMap;

use narthex::argv;
use narthex::failures::Failure;
use narthex::ir::model::{Descriptor, Document, Input, Node};
use narthex::serde_json::{Map, Value, json};

/// One command and its full path, including the root application name.
pub(crate) struct CommandEntry {
    pub path: Vec<String>,
    pub descriptor: Descriptor,
}

/// Walk commands in the IR's declaration order: a node's own command, mounted
/// commands, then mounted apps, recursively.
pub(crate) fn commands(document: &Document) -> Vec<CommandEntry> {
    let mut found = Vec::new();
    let mut path = vec![document.node.name.clone()];
    walk_node(&document.node, &mut path, &mut found);
    found
}

fn walk_node(node: &Node, path: &mut Vec<String>, found: &mut Vec<CommandEntry>) {
    let Some(full) = &node.full else {
        return;
    };
    if let Some(command) = &full.command {
        found.push(CommandEntry {
            path: path.clone(),
            descriptor: command.clone(),
        });
    }
    for mount in &full.commands {
        path.push(mount.name.clone());
        found.push(CommandEntry {
            path: path.clone(),
            descriptor: mount.command.clone(),
        });
        path.pop();
    }
    for app in &full.apps {
        path.push(app.name.clone());
        walk_node(app, path, found);
        path.pop();
    }
}

/// Every command path as it is typed, one string per command.
pub(crate) fn paths(document: &Document) -> Value {
    Value::Array(
        commands(document)
            .into_iter()
            .map(|entry| Value::String(entry.path.join(" ")))
            .collect(),
    )
}

/// One route record per command. `has_http` remains false: this is the CLI
/// half of a route, just as in the Python tools.
pub(crate) fn routes(document: &Document) -> Value {
    let records = commands(document)
        .into_iter()
        .map(|entry| {
            let flags = entry
                .descriptor
                .params
                .iter()
                .map(|param| {
                    if param.positional {
                        format!("<{}>", param.name)
                    } else if param.r#type == "bool" {
                        param.flag.clone().unwrap_or_default()
                    } else {
                        format!(
                            "{} <{}>",
                            param.flag.clone().unwrap_or_default(),
                            param.name
                        )
                    }
                })
                .collect::<Vec<_>>();
            json!({
                "path": entry.path,
                "command": entry.path.iter().skip(1).cloned().collect::<Vec<_>>().join(" "),
                "flags": flags,
                "summary": entry.descriptor.summary,
                "module": entry.descriptor.module.unwrap_or_default(),
                "file": entry.descriptor.file.unwrap_or_default(),
                "line": entry.descriptor.line.unwrap_or(0),
                "has_http": false,
            })
        })
        .collect::<Vec<_>>();
    Value::Array(records)
}

/// One record per command/dependency pair, retaining declaration cache policy.
pub(crate) fn dependencies(document: &Document, why: Option<&str>) -> Value {
    let mut records = Vec::new();
    for entry in commands(document) {
        for dependency in &entry.descriptor.depends {
            if why.is_some_and(|name| name != dependency.name) {
                continue;
            }
            records.push(json!({
                "command": if entry.path.len() > 1 {
                    entry.path.iter().skip(1).cloned().collect::<Vec<_>>().join(" ")
                } else {
                    entry.path.first().cloned().unwrap_or_default()
                },
                "name": dependency.name,
                "module": dependency.module.clone().unwrap_or_default(),
                "returns": dependency.returns.r#type.clone().unwrap_or_else(|| "Any".to_string()),
                "cached": dependency.use_cache,
                "file": dependency.file.clone().unwrap_or_default(),
                "line": dependency.line.unwrap_or(0),
            }));
        }
    }
    Value::Array(records)
}

/// Find a descriptor by its full command path.
pub(crate) fn descriptor_at<'a>(document: &'a Document, path: &[String]) -> Option<&'a Descriptor> {
    let mut node = &document.node;
    for word in path.iter().skip(1) {
        let full = node.full.as_ref()?;
        if let Some(app) = full.apps.iter().find(|app| &app.name == word) {
            node = app;
            continue;
        }
        return full
            .commands
            .iter()
            .find(|mount| &mount.name == word)
            .map(|mount| &mount.command);
    }
    node.full.as_ref()?.command.as_ref()
}

/// Explain one command line using the core's own walker and binder.
pub(crate) fn explain(
    document: &Document,
    words: &[String],
    env: &HashMap<String, String>,
) -> Result<Value, Failure> {
    if words.is_empty() {
        return Err(
            Failure::internal("explain needs a command line").with_hint("narthex explain -- help")
        );
    }
    let words = if words.first() == Some(&document.node.name) {
        &words[1..]
    } else {
        words
    };
    let outcome = argv::bind(&document.node, words, env)
        .map_err(|refusal| Failure::usage(refusal.message()))?;
    let bound = match outcome {
        argv::Outcome::Run(bound) => bound,
        argv::Outcome::Prompt { name, .. } => {
            return Err(Failure::usage(format!("missing {name}")));
        }
        argv::Outcome::Help { path, .. } => {
            return Err(Failure::internal(format!(
                "'{}' is a group; explain one of its commands",
                path.join(" ")
            )));
        }
        argv::Outcome::Version => {
            return Err(Failure::usage("explain cannot explain --version"));
        }
    };
    let descriptor = descriptor_at(document, &bound.path)
        .ok_or_else(|| Failure::internal(format!("'{}' is not a command", bound.path.join(" "))))?;
    let inputs = descriptor
        .params
        .iter()
        .map(|param| {
            json!({
                "name": param.name,
                "flag": if param.positional { Value::Null } else { param.flag.clone().map(Value::String).unwrap_or(Value::Null) },
                "type": param.r#type,
                "required": param.required,
                "default": param.default,
            })
        })
        .collect::<Vec<_>>();
    let mut values = Map::new();
    for (name, value) in bound.values {
        let secret = descriptor
            .params
            .iter()
            .any(|param| param.name == name && param.secret);
        values.insert(
            name,
            if secret {
                Value::String("<redacted>".to_string())
            } else {
                value
            },
        );
    }
    Ok(json!({
        "path": bound.path,
        "summary": descriptor.summary,
        "inputs": inputs,
        "depends": descriptor.depends.iter().map(|item| item.name.clone()).collect::<Vec<_>>(),
        "called": true,
        "args": words.join(" "),
        "values": values,
    }))
}

/// Render the Markdown command reference from the IR.
pub(crate) fn reference(document: &Document) -> String {
    let name = &document.node.name;
    let mut lines = vec![format!("# {name}"), String::new()];
    if let Some(full) = &document.node.full
        && !full.help.is_empty()
    {
        lines.push(full.help.clone());
        lines.push(String::new());
    }
    let entries = commands(document);
    if entries.is_empty() {
        lines.push("This app declares no commands.".to_string());
        lines.push(String::new());
        return finish(lines);
    }
    lines.push(format!("{} command(s).", entries.len()));
    lines.push(String::new());
    lines.push("| Command | Summary |".to_string());
    lines.push("| --- | --- |".to_string());
    for entry in &entries {
        let summary = if entry.descriptor.summary.is_empty() {
            "—".to_string()
        } else {
            entry.descriptor.summary.replace('|', "\\|")
        };
        lines.push(format!(
            "| [{}](#{}) | {} |",
            code(&entry.path.join(" ")),
            anchor(&entry.path),
            summary
        ));
    }
    lines.push(String::new());
    for entry in &entries {
        lines.extend(section(entry));
    }
    finish(lines)
}

fn finish(mut lines: Vec<String>) -> String {
    while lines.last().is_some_and(String::is_empty) {
        lines.pop();
    }
    let mut text = lines.join("\n");
    text.push('\n');
    text
}

fn anchor(path: &[String]) -> String {
    path.join("-").replace('_', "-").to_lowercase()
}

fn code(text: &str) -> String {
    let mut fence = "`".to_string();
    while text.contains(fence.as_str()) {
        fence.push('`');
    }
    if fence == "`" {
        format!("`{text}`")
    } else {
        format!("{fence} {text} {fence}")
    }
}

fn usage(path: &[String], descriptor: &Descriptor) -> String {
    let mut words = vec!["narthex".to_string()];
    words.extend(path.iter().skip(1).cloned());
    for param in &descriptor.params {
        if param.positional {
            words.push(if param.required {
                format!("<{}>", param.name)
            } else {
                format!("[{}]", param.name)
            });
        }
    }
    if descriptor.params.iter().any(|param| !param.positional) {
        words.push("[options]".to_string());
    }
    words.join(" ")
}

fn section(entry: &CommandEntry) -> Vec<String> {
    let descriptor = &entry.descriptor;
    let mut lines = vec![
        format!("### {}", code(&entry.path.join(" "))),
        String::new(),
    ];
    if !descriptor.summary.is_empty() {
        lines.push(descriptor.summary.clone());
        lines.push(String::new());
    }
    if !descriptor.description.is_empty() {
        lines.push(descriptor.description.clone());
        lines.push(String::new());
    }
    lines.push("```console".to_string());
    lines.push(format!("$ {}", usage(&entry.path, descriptor)));
    lines.push("```".to_string());
    lines.push(String::new());
    let positionals = param_rows(descriptor, true);
    let options = param_rows(descriptor, false);
    let no_inputs = positionals.is_empty() && options.is_empty();
    if !positionals.is_empty() {
        lines.push("| Argument | Type | Default | Required | Help |".to_string());
        lines.push("| --- | --- | --- | --- | --- |".to_string());
        lines.extend(positionals);
        lines.push(String::new());
    }
    if !options.is_empty() {
        lines.push("| Option | Type | Default | Required | Help |".to_string());
        lines.push("| --- | --- | --- | --- | --- |".to_string());
        lines.extend(options);
        lines.push(String::new());
    }
    if no_inputs {
        lines.push("No inputs.".to_string());
        lines.push(String::new());
    }
    if !descriptor.depends.is_empty() {
        let asked = descriptor
            .depends
            .iter()
            .map(|item| code(&item.name))
            .collect::<Vec<_>>()
            .join(", ");
        lines.push(format!("Depends on {asked}."));
        lines.push(String::new());
    }
    if let Some(file) = &descriptor.file {
        lines.push(format!(
            "Defined at `{}:{}`.",
            file,
            descriptor.line.unwrap_or(0)
        ));
        lines.push(String::new());
    }
    lines
}

fn param_rows(descriptor: &Descriptor, positional: bool) -> Vec<String> {
    descriptor
        .params
        .iter()
        .filter(|param| param.positional == positional)
        .map(|param| {
            let spelling = if positional {
                code(&param.name)
            } else {
                code(param.flag.as_deref().unwrap_or_default())
            };
            format!(
                "| {} | {} | {} | {} | {} |",
                spelling,
                code(if param.r#type.is_empty() {
                    "any"
                } else {
                    &param.r#type
                }),
                default(param),
                if param.required { "yes" } else { "no" },
                param.help.clone().unwrap_or_else(|| "—".to_string())
            )
        })
        .collect()
}

fn default(param: &Input) -> String {
    if param.secret || param.default.is_null() {
        return "—".to_string();
    }
    match &param.default {
        Value::Bool(true) => "on".to_string(),
        Value::Bool(false) => "off".to_string(),
        Value::String(text) => code(text),
        other => code(&other.to_string()),
    }
}

/// Validate named return models when `--strict` is requested.
///
/// Native IR is already shape-validated by the core reader. Strict mode adds
/// the reference's model-family rule: a qualname must resolve to a definition
/// in `$defs`, and that definition must not be the permissive `plain` fallback.
pub(crate) fn strict(document: &Document) -> Result<(), Failure> {
    validate_models(&document.to_value(), document.defs.as_ref())
}

fn validate_models(value: &Value, defs: Option<&Map<String, Value>>) -> Result<(), Failure> {
    match value {
        Value::Object(object) => {
            if let Some(names) = object
                .get("returns")
                .and_then(|returns| returns.get("qualnames"))
                .and_then(Value::as_array)
            {
                for name in names.iter().filter_map(Value::as_str) {
                    let definition = defs
                        .and_then(|definitions| definitions.get(name))
                        .ok_or_else(|| {
                            Failure::internal(format!(
                                "cannot describe {name}: no definition in $defs"
                            ))
                        })?;
                    let kind = definition
                        .get("x-narthex-model")
                        .and_then(Value::as_str)
                        .unwrap_or_default();
                    if !["dataclass", "typeddict", "namedtuple", "enum", "pydantic"].contains(&kind)
                    {
                        return Err(Failure::internal(format!(
                            "{name} is not a dataclass, TypedDict, NamedTuple, Enum or pydantic model"
                        )));
                    }
                }
            }
            for (key, child) in object {
                if key != "$defs" && key != "depends" && key != "hooks" {
                    validate_models(child, defs)?;
                }
            }
        }
        Value::Array(items) => {
            for item in items {
                validate_models(item, defs)?;
            }
        }
        _ => {}
    }
    Ok(())
}

/// Compare an on-disk manifest with the canonical document. The first changed
/// line is reported, and malformed JSON is called out rather than hidden.
pub(crate) fn manifest_difference(written: &str, document: &Document) -> Option<String> {
    let current = document.to_manifest();
    if written == current {
        return None;
    }
    if narthex::serde_json::from_str::<Value>(written).is_err() {
        return Some("the manifest is not JSON: invalid JSON".to_string());
    }
    let old = written.lines().collect::<Vec<_>>();
    let new = current.lines().collect::<Vec<_>>();
    for (index, (was, now)) in old.iter().zip(new.iter()).enumerate() {
        if was != now {
            return Some(format!(
                "line {} was {}, the code says {}",
                index + 1,
                python_string(was),
                python_string(now)
            ));
        }
    }
    let (longer, what) = if new.len() > old.len() {
        (&new, "missing")
    } else {
        (&old, "extra")
    };
    let number = old.len().min(new.len()) + 1;
    Some(format!(
        "line {number} is {what} in the manifest: {}",
        python_string(longer.last().copied().unwrap_or_default())
    ))
}

fn python_string(text: &str) -> String {
    let escaped = text
        .replace('\\', "\\\\")
        .replace('\'', "\\'")
        .replace('\n', "\\n")
        .replace('\r', "\\r")
        .replace('\t', "\\t");
    format!("'{escaped}'")
}

/// Project an IR tree into the OpenCLI Description shape. This is deliberately
/// lossy: hooks, dependencies and renderer details stay in the native IR.
pub(crate) fn opencli(document: &Document, version: &str) -> Value {
    let mut info = Map::new();
    info.insert(
        "title".to_string(),
        Value::String(document.node.name.clone()),
    );
    info.insert("version".to_string(), Value::String(version.to_string()));
    if let Some(full) = &document.node.full
        && !full.help.is_empty()
    {
        info.insert("summary".to_string(), Value::String(full.help.clone()));
    }
    json!({
        "$schema": "https://raw.githubusercontent.com/spectreconsole/open-cli/main/schema.json",
        "opencli": "0.1",
        "command": opencli_node(&document.node.name, &document.node),
        "info": info,
    })
}

fn opencli_node(name: &str, node: &Node) -> Value {
    let mut command = Map::new();
    command.insert("name".to_string(), Value::String(name.to_string()));
    let Some(full) = &node.full else {
        return Value::Object(command);
    };
    if !full.help.is_empty() {
        command.insert("description".to_string(), Value::String(full.help.clone()));
    }
    if let Some(own) = &full.command {
        opencli_inputs(&own.params, &mut command);
    }
    let mut children = full
        .commands
        .iter()
        .map(opencli_wrapper)
        .collect::<Vec<_>>();
    children.extend(full.apps.iter().map(|app| opencli_node(&app.name, app)));
    if !children.is_empty() {
        command.insert("commands".to_string(), Value::Array(children));
    }
    Value::Object(command)
}

fn opencli_wrapper(mount: &narthex::ir::model::Mount) -> Value {
    let descriptor = &mount.command;
    let mut command = Map::new();
    command.insert("name".to_string(), Value::String(mount.name.clone()));
    let prose = [descriptor.summary.clone(), descriptor.description.clone()]
        .into_iter()
        .filter(|text| !text.is_empty())
        .collect::<Vec<_>>()
        .join("\n\n");
    if !prose.is_empty() {
        command.insert("description".to_string(), Value::String(prose));
    }
    if descriptor.builtin {
        command.insert("hidden".to_string(), Value::Bool(true));
    }
    opencli_inputs(&descriptor.params, &mut command);
    Value::Object(command)
}

fn opencli_inputs(params: &[Input], command: &mut Map<String, Value>) {
    let options = params
        .iter()
        .filter(|param| !param.positional)
        .map(opencli_option)
        .collect::<Vec<_>>();
    let arguments = params
        .iter()
        .filter(|param| param.positional)
        .map(opencli_argument)
        .collect::<Vec<_>>();
    if !options.is_empty() {
        command.insert("options".to_string(), Value::Array(options));
    }
    if !arguments.is_empty() {
        command.insert("arguments".to_string(), Value::Array(arguments));
    }
}

fn opencli_option(param: &Input) -> Value {
    let mut option = Map::new();
    option.insert(
        "name".to_string(),
        Value::String(
            param
                .flag
                .clone()
                .unwrap_or_else(|| format!("--{}", param.name.replace('_', "-"))),
        ),
    );
    if param.required {
        option.insert("required".to_string(), Value::Bool(true));
    }
    if let Some(help) = &param.help {
        option.insert("description".to_string(), Value::String(help.clone()));
    }
    let mut metadata = Vec::new();
    if !param.r#type.is_empty() {
        metadata.push(json!({"name": "x-narthex-type", "value": param.r#type}));
    }
    if !param.default.is_null() {
        metadata.push(json!({"name": "x-narthex-default", "value": param.default}));
    }
    if !metadata.is_empty() {
        option.insert("metadata".to_string(), Value::Array(metadata));
    }
    if param.r#type != "bool" {
        let mut value = Map::new();
        value.insert("name".to_string(), Value::String(param.name.clone()));
        value.insert("required".to_string(), Value::Bool(true));
        value.insert("arity".to_string(), arity(param.variadic, true));
        if let Some(choices) = &param.choices {
            value.insert(
                "acceptedValues".to_string(),
                Value::Array(
                    choices
                        .iter()
                        .map(|choice| Value::String(choice.to_string()))
                        .collect(),
                ),
            );
        }
        option.insert(
            "arguments".to_string(),
            Value::Array(vec![Value::Object(value)]),
        );
    }
    Value::Object(option)
}

fn opencli_argument(param: &Input) -> Value {
    let mut argument = Map::new();
    argument.insert("name".to_string(), Value::String(param.name.clone()));
    if param.required {
        argument.insert("required".to_string(), Value::Bool(true));
    }
    argument.insert("arity".to_string(), arity(param.variadic, param.required));
    if let Some(choices) = &param.choices {
        argument.insert(
            "acceptedValues".to_string(),
            Value::Array(
                choices
                    .iter()
                    .map(|choice| Value::String(choice.to_string()))
                    .collect(),
            ),
        );
    }
    let mut metadata = Vec::new();
    if !param.r#type.is_empty() {
        metadata.push(json!({"name": "x-narthex-type", "value": param.r#type}));
    }
    if !param.default.is_null() {
        metadata.push(json!({"name": "x-narthex-default", "value": param.default}));
    }
    if !metadata.is_empty() {
        argument.insert("metadata".to_string(), Value::Array(metadata));
    }
    Value::Object(argument)
}

fn arity(variadic: bool, required: bool) -> Value {
    let mut arity = Map::new();
    arity.insert(
        "minimum".to_string(),
        Value::from(if required { 1 } else { 0 }),
    );
    if !variadic {
        arity.insert("maximum".to_string(), Value::from(1));
    }
    Value::Object(arity)
}

#[cfg(test)]
mod tests {
    use super::*;
    use narthex::{App, Command};

    fn document() -> Document {
        App::builder("demo")
            .command(
                Command::new("hello")
                    .summary("Say hello.")
                    .param(narthex::Param::argument("name"))
                    .handler("demo", "hello", |_| async {
                        Ok(Value::String("hello".to_string()))
                    }),
            )
            .build()
            .document()
            .clone()
    }

    #[test]
    fn projections_include_the_command_and_its_input() {
        let document = document();
        let paths = paths(&document);
        assert!(
            paths
                .as_array()
                .is_some_and(|items| items.contains(&json!("demo hello")))
        );
        let routes = routes(&document);
        assert_eq!(routes[0]["flags"], json!(["<name>"]));
        assert!(reference(&document).contains("### `demo hello`"));
    }

    #[test]
    fn explain_uses_the_core_binder() {
        let document = document();
        let record = explain(
            &document,
            &["hello".to_string(), "Ada".to_string()],
            &HashMap::new(),
        )
        .expect("the line resolves");
        assert_eq!(record["values"]["name"], "Ada");
        assert_eq!(record["path"], json!(["demo", "hello"]));
    }

    #[test]
    fn strict_mode_requires_named_model_definitions() {
        let document = App::builder("demo")
            .command(Command::new("show").returns("Invoice", &["demo.Invoice"]))
            .build()
            .document()
            .clone();
        assert!(strict(&document).is_err());
        let mut value = document.to_value();
        value["$defs"] = json!({
            "demo.Invoice": {"x-narthex-model": "dataclass"}
        });
        let document = narthex::ir::read_document(&value.to_string()).unwrap();
        let result = strict(&document);
        assert!(result.is_ok(), "{result:?}");
    }
}
