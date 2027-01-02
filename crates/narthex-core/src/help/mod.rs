//! Help text: the context a template is given, the built-in template's own
//! bytes, and the wrap the output port lays them out with (task-32).
//!
//! Python renders `output/help.txt.j2` with `help_context` and lets the
//! terminal's width wrap the result; this module is those three steps in
//! order, byte for byte. The fixtures under `tests/fixtures/help/` are what
//! `narthex.output.help` and `narthex.output.rich` answer, so the renderer is
//! judged against Python's output rather than against a re-reading of the
//! template.

use serde_json::{Value, json};

use crate::ir::model::{Descriptor, Input as IrInput, Node};

use super::argv::parsing::{negatable, positionals, repeatable};

/// The left column of a help row, in columns: under it the right starts at 24.
const COLUMN: usize = 22;

/// One row under `commands:` or `sub-apps:`: the name and its one line.
#[derive(Debug, Clone, PartialEq)]
pub struct NamedRow {
    pub name: String,
    pub summary: String,
}

/// One row under `global options:`: the spellings and their help.
#[derive(Debug, Clone, PartialEq)]
pub struct FlagRow {
    pub flags: String,
    pub help: String,
}

/// One input as the template is given it: its spelling, its notes, and the
/// default it shows (redacted by the IR before it ever got here).
#[derive(Debug, Clone, PartialEq)]
pub struct HelpInput {
    pub name: String,
    pub flag: String,
    pub metavar: String,
    pub positional: bool,
    pub repeatable: bool,
    pub negatable: bool,
    pub help: String,
    pub choices: Vec<String>,
    pub secret: bool,
    pub variadic: bool,
    pub required: bool,
    pub default: Option<String>,
}

/// What a help template is rendered with for one node of the tree: its usage,
/// what it does, and what is under it (Python's `help_context`).
#[derive(Debug, Clone, PartialEq)]
pub struct Context {
    pub path: String,
    pub usage: String,
    pub summary: String,
    pub description: String,
    pub app_help: String,
    pub commands: Vec<NamedRow>,
    pub apps: Vec<NamedRow>,
    pub arguments: Vec<HelpInput>,
    pub options: Vec<HelpInput>,
    pub globals: Vec<FlagRow>,
}

fn row_value(name: &str, summary: &str) -> Value {
    json!({"name": name, "summary": summary})
}

fn input_value(item: &HelpInput) -> Value {
    json!({
        "name": item.name,
        "flag": item.flag,
        "metavar": item.metavar,
        "positional": item.positional,
        "repeatable": item.repeatable,
        "negatable": item.negatable,
        "help": item.help,
        "choices": item.choices,
        "secret": item.secret,
        "variadic": item.variadic,
        "required": item.required,
        "default": item.default,
    })
}

fn flag_value(item: &FlagRow) -> Value {
    json!({"flags": item.flags, "help": item.help})
}

impl Context {
    /// The context as the fixtures hold it: an object in the field order the
    /// reference's `help_context` builds, so a byte-equal string compares.
    pub fn to_value(&self) -> Value {
        json!({
            "path": self.path,
            "usage": self.usage,
            "summary": self.summary,
            "description": self.description,
            "app_help": self.app_help,
            "commands": self.commands.iter().map(|item| row_value(&item.name, &item.summary)).collect::<Vec<_>>(),
            "apps": self.apps.iter().map(|item| row_value(&item.name, &item.summary)).collect::<Vec<_>>(),
            "arguments": self.arguments.iter().map(input_value).collect::<Vec<_>>(),
            "options": self.options.iter().map(input_value).collect::<Vec<_>>(),
            "globals": self.globals.iter().map(flag_value).collect::<Vec<_>>(),
        })
    }
}

/// The root flags as help shows them: spellings and descriptions, in the
/// order `core/vocabulary.py` declares them. The agent surface's skill
/// document lists the same rows (task-96), from the one table.
pub fn global_flags() -> Vec<FlagRow> {
    globals()
}

/// The root flags as help shows them: spellings and descriptions, in the
/// order `core/vocabulary.py` declares them.
fn globals() -> Vec<FlagRow> {
    [
        ("-h, --help", "Show this help and exit."),
        (
            "--json",
            "Write records as NDJSON, one JSON document per line.",
        ),
        (
            "--table",
            "Lay records out as a table even when stdout is not a terminal.",
        ),
        (
            "--dry-run",
            "Run a command's plan steps without their bodies.",
        ),
        ("--no-input", "Never prompt; a missing input is an error."),
        ("-y, --yes", "Answer every confirmation with yes."),
        ("--set KEY=VALUE", "Override one setting; may be repeated."),
        ("--debug", "Print a traceback when a command fails."),
        ("--no-color", "Write no ANSI styles."),
        ("--version", "Print the version of the app and exit."),
    ]
    .into_iter()
    .map(|(flags, help)| FlagRow {
        flags: flags.to_string(),
        help: help.to_string(),
    })
    .collect()
}

/// The metavar an input is spelled with: its name in upper case, dashes where
/// underscores stood (Python's `_metavar`).
fn metavar(param: &IrInput) -> String {
    param.name.replace('_', "-").to_uppercase()
}

/// What `str()` says of a JSON value the way the help shows a default or a
/// choice: a string as it is, a bool Python's way, containers with their
/// elements repr'd (Python's `str` of the value).
fn show(value: &Value) -> String {
    match value {
        Value::String(text) => text.clone(),
        Value::Bool(flag) => if *flag { "True" } else { "False" }.to_string(),
        other => crate::ir::error::python_repr(other),
    }
}

/// The default one input shows: nothing for a required input or a null
/// default, and the IR's already-redacted text otherwise. A `Secret` default
/// reaches the IR as `Secret(********)` (its repr); the help shows the mask
/// itself, which is what `str(Secret)` says.
fn default_of(param: &IrInput) -> Option<String> {
    if param.required || matches!(param.default, Value::Null) {
        return None;
    }
    let shown = show(&param.default);
    if param.r#type.starts_with("Secret[")
        && let Some(inner) = shown
            .strip_prefix("Secret(")
            .and_then(|rest| rest.strip_suffix(')'))
    {
        return Some(inner.to_string());
    }
    Some(shown)
}

/// One input as the template is given it (Python's `_input`).
fn help_input(param: &IrInput) -> HelpInput {
    HelpInput {
        name: param.name.clone(),
        flag: param.flag.clone().unwrap_or_default(),
        metavar: metavar(param),
        positional: param.positional,
        repeatable: repeatable(param),
        negatable: negatable(param),
        help: param.help.clone().unwrap_or_default(),
        choices: param
            .choices
            .as_ref()
            .map(|choices| choices.iter().map(show).collect())
            .unwrap_or_default(),
        secret: param.secret,
        variadic: param.variadic,
        required: param.required && !param.variadic,
        default: default_of(param),
    }
}

/// The first line of a help text: the one-line summary of a group that has no
/// command summary of its own.
fn first_line(help: &str) -> String {
    help.split('\n').next().unwrap_or("").to_string()
}

/// The child a row names: a command's own summary, else the first line of the
/// group's help it hangs under (Python's `Node.summary`).
fn command_row(name: &str, mount: &Descriptor, under: &Node) -> NamedRow {
    let summary = if mount.summary.is_empty() {
        first_line(&node_help(under))
    } else {
        mount.summary.clone()
    };
    NamedRow {
        name: name.to_string(),
        summary,
    }
}

/// The app a row names: its command's summary, else the first line of its own
/// help.
fn app_row(node: &Node) -> NamedRow {
    let summary = match node.full.as_ref().and_then(|full| full.command.as_ref()) {
        Some(command) if !command.summary.is_empty() => command.summary.clone(),
        _ => first_line(&node_help(node)),
    };
    NamedRow {
        name: node.name.clone(),
        summary,
    }
}

/// Where a path stands: on a node of the tree, or on a command that hangs as
/// a mount of its parent (the IR has no node for a command of its own).
#[derive(Debug, Clone, Copy)]
pub enum Place<'a> {
    /// A root, an app or a group: the node itself.
    Node(&'a Node),
    /// A command word: the node that mounts it, and the command behind it.
    Command(&'a Node, &'a Descriptor),
}

/// The place `path` names from `root`: the last word may be an app to step
/// into or a command to stand on, and anything else is not a place.
pub fn place_at<'a>(root: &'a Node, path: &[String]) -> Option<Place<'a>> {
    let (last, parent_path) = path.split_last()?;
    if parent_path.is_empty() && last == &root.name {
        return Some(Place::Node(root));
    }
    let mut node = root;
    for name in parent_path.iter().skip(1) {
        let full = node.full.as_ref()?;
        node = full.apps.iter().find(|app| &app.name == name)?;
    }
    let full = node.full.as_ref()?;
    if let Some(mount) = full.commands.iter().find(|mount| &mount.name == last) {
        return Some(Place::Command(node, &mount.command));
    }
    let app = full.apps.iter().find(|app| &app.name == last)?;
    Some(Place::Node(app))
}

/// The help text of a node: its own, empty when it has none (Python reads
/// the same key off the group the node is).
fn node_help(node: &Node) -> String {
    node.full
        .as_ref()
        .map(|full| full.help.clone())
        .unwrap_or_default()
}

/// What a help template is given for the place `path` names: its usage, what
/// it does, and what is under it (Python's `help_context`).
pub fn context(root: &Node, path: &[String]) -> Context {
    let place = place_at(root, path).unwrap_or(Place::Node(root));
    let (node, command): (&Node, Option<&Descriptor>) = match place {
        Place::Node(node) => (
            node,
            node.full.as_ref().and_then(|full| full.command.as_ref()),
        ),
        Place::Command(node, command) => (node, Some(command)),
    };
    // A command path describes the command, with no children of its own; a
    // node path describes the node, children and all.
    let is_command = matches!(place, Place::Command(..));

    let mut usage = vec![path.join(" ")];
    if !is_command && has_children(node) {
        usage.push(if command.is_some() {
            "[<command>]".to_string()
        } else {
            "<command>".to_string()
        });
    }
    usage.push("[options]".to_string());
    if let Some(command) = command {
        usage.extend(positionals(command).into_iter().map(metavar));
    }

    let app_help = if command.is_none() {
        node_help(node)
    } else {
        String::new()
    };

    let full = if is_command { None } else { node.full.as_ref() };
    Context {
        path: path.join(" "),
        usage: usage.join(" "),
        summary: command
            .map(|command| command.summary.clone())
            .unwrap_or_default(),
        description: command
            .map(|command| command.description.clone())
            .unwrap_or_default(),
        app_help,
        commands: full
            .map(|full| {
                full.commands
                    .iter()
                    .map(|mount| command_row(&mount.name, &mount.command, node))
                    .collect()
            })
            .unwrap_or_default(),
        apps: full
            .map(|full| full.apps.iter().map(app_row).collect())
            .unwrap_or_default(),
        arguments: command
            .map(|command| positionals(command).into_iter().map(help_input).collect())
            .unwrap_or_default(),
        options: command
            .map(|command| {
                command
                    .params
                    .iter()
                    .filter(|param| !param.positional)
                    .map(help_input)
                    .collect()
            })
            .unwrap_or_default(),
        globals: globals(),
    }
}

/// True when a node has commands or sub-apps under it (Python's `is_app`).
fn has_children(node: &Node) -> bool {
    node.full
        .as_ref()
        .is_some_and(|full| !full.commands.is_empty() || !full.apps.is_empty())
}

/// One row of a section: the macro of `help.txt.j2`, spelled out. An empty
/// right stands alone; a short left is padded to the column; a left that
/// fills it sends the right to the next line, under the column.
fn row(left: &str, right: &str) -> String {
    if right.is_empty() {
        return format!("  {left}");
    }
    let width = left.chars().count();
    if width < COLUMN {
        let pad = " ".repeat(COLUMN - width);
        format!("  {left}{pad}{right}")
    } else {
        format!("  {left}\n  {}{right}", " ".repeat(COLUMN))
    }
}

/// The built-in template's bytes for one context: the usage line, what the
/// node says, the rows under it, and always the root's flags last.
pub fn render(context: &Context) -> String {
    let mut out = format!("usage: {}\n", context.usage);
    if !context.summary.is_empty() {
        out.push('\n');
        out.push_str(&context.summary);
        out.push('\n');
    }
    if !context.description.is_empty() {
        out.push('\n');
        out.push_str(&context.description);
        out.push('\n');
    }
    if !context.app_help.is_empty() {
        out.push('\n');
        out.push_str(&context.app_help);
        out.push('\n');
    }
    if !context.commands.is_empty() {
        out.push_str("\ncommands:\n");
        for item in &context.commands {
            out.push_str(&row(&item.name, &item.summary));
            out.push('\n');
        }
    }
    if !context.apps.is_empty() {
        out.push_str("\nsub-apps:\n");
        for item in &context.apps {
            out.push_str(&row(&item.name, &item.summary));
            out.push('\n');
        }
    }
    if !context.arguments.is_empty() {
        out.push_str("\narguments:\n");
        for item in &context.arguments {
            out.push_str(&row(&spell(item), &notes(item)));
            out.push('\n');
        }
    }
    if !context.options.is_empty() {
        out.push_str("\noptions:\n");
        for item in &context.options {
            out.push_str(&row(&spell(item), &notes(item)));
            out.push('\n');
        }
    }
    out.push_str("\nglobal options:\n");
    for item in &context.globals {
        out.push_str(&row(&item.flags, &item.help));
        out.push('\n');
    }
    out
}

/// How one input is spelled: a positional its metavar (and `...` when it
/// takes the rest), a switch its two spellings, an option its flag and
/// metavar (and `...` when it may repeat).
fn spell(item: &HelpInput) -> String {
    if item.positional {
        if item.variadic {
            return format!("{} ...", item.metavar);
        }
        return item.metavar.clone();
    }
    if item.negatable {
        if item.flag.is_empty() {
            return String::new();
        }
        return format!("{}, --no-{}", item.flag, &item.flag[2..]);
    }
    if item.repeatable {
        return format!("{} {} ...", item.flag, item.metavar);
    }
    format!("{} {}", item.flag, item.metavar)
}

/// The notes beside one input: its help, then its choices, its secret, and
/// either `[required]` or its default.
fn notes(item: &HelpInput) -> String {
    let mut parts: Vec<String> = Vec::new();
    if !item.help.is_empty() {
        parts.push(item.help.clone());
    }
    if !item.choices.is_empty() {
        parts.push(format!("({})", item.choices.join("|")));
    }
    if item.secret {
        parts.push("(secret)".to_string());
    }
    if item.required {
        parts.push("[required]".to_string());
    } else if let Some(default) = &item.default {
        parts.push(format!("(default: {default})"));
    }
    parts.join(" ")
}

/// The help text laid out for a terminal of `width`: every line of it
/// word-wrapped the way the output port wraps it, overlong words folded at
/// the width, and each line trimmed of the spaces the wrap left behind.
pub fn wrap(text: &str, width: usize) -> String {
    let mut out: Vec<String> = Vec::new();
    for source in text.split('\n') {
        out.extend(wrap_line(source, width));
    }
    // The port trims every line, then ends the text with one newline.
    let mut trimmed: Vec<String> = out
        .into_iter()
        .map(|line| line.trim_end().to_string())
        .collect();
    while trimmed.last().is_some_and(|line| line.is_empty()) {
        trimmed.pop();
    }
    let mut joined = trimmed.join("\n");
    joined.push('\n');
    joined
}

/// One source line, wrapped: words keep the spaces that follow them, a word
/// that will not fit starts the next line, and one longer than the width is
/// folded at it.
pub(crate) fn wrap_line(source: &str, width: usize) -> Vec<String> {
    if source.chars().count() <= width {
        return vec![source.to_string()];
    }
    let mut lines: Vec<String> = Vec::new();
    let mut current = String::new();
    let mut current_width = 0usize;
    // The tokens: each word with the spaces that follow it, so a run of
    // padding spaces survives the wrap that does not break inside it.
    let mut tokens: Vec<String> = Vec::new();
    let mut word = String::new();
    let mut spaces = String::new();
    for character in source.chars() {
        if character == ' ' {
            if !word.is_empty() {
                tokens.push(std::mem::take(&mut word));
            }
            spaces.push(character);
        } else {
            if !spaces.is_empty() {
                if word.is_empty() && !tokens.is_empty() {
                    // A run of spaces after a word belongs to that word.
                    let last = tokens.last_mut().expect("a word precedes the spaces");
                    last.push_str(&std::mem::take(&mut spaces));
                } else {
                    tokens.push(std::mem::take(&mut spaces));
                }
            }
            word.push(character);
        }
    }
    if !word.is_empty() {
        tokens.push(word);
    }
    if !spaces.is_empty() {
        if let Some(last) = tokens.last_mut() {
            last.push_str(&spaces);
        } else {
            tokens.push(spaces);
        }
    }

    for token in tokens {
        let bare = token.trim_end_matches(' ');
        let bare_width = bare.chars().count();
        let token_width = token.chars().count();
        // The fit counts the word, not the spaces that follow it: a line ends
        // with the word that reaches the width, and its spaces are trimmed
        // there (Python's `Text.wrap` checks the word the same way).
        if current_width + bare_width <= width {
            current.push_str(&token);
            current_width += token_width;
            continue;
        }
        if bare_width > width {
            // A word wider than the line: fill the line to the width, fold
            // the rest onto the next, and keep folding until it is spent.
            if current_width > 0 {
                lines.push(std::mem::take(&mut current));
            }
            let mut rest: Vec<char> = bare.chars().collect();
            while rest.len() > width {
                let head: String = rest[..width].iter().collect();
                lines.push(head);
                rest = rest[width..].to_vec();
            }
            current = rest.iter().collect();
            current_width = current.chars().count();
            // The spaces that followed the word continue the new line.
            let trailing = &token[bare.len()..];
            current.push_str(trailing);
            current_width += trailing.chars().count();
            continue;
        }
        // The word starts the next line; the spaces that followed it stay on
        // the line they filled and are trimmed there.
        lines.push(std::mem::take(&mut current));
        current = token.to_string();
        current_width = token_width;
    }
    if !current.is_empty() || lines.is_empty() {
        lines.push(current);
    }
    lines
}
