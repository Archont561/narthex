//! The skill document: what an agent reads about the app.
//!
//! The reference renders `narthex/agents/templates/Skill.md.j2`; the layout is
//! the template's, byte for byte, so an agent that read one face's document
//! reads the other's. Everything in it comes from the declaration: the
//! frontmatter names the app, the commands are the exposed ones in tree order
//! with their inputs, then the root flags and the settings.

use crate::help::global_flags;
use crate::ir::model::Setting as SettingBody;
use crate::ir::model::{Input, Node};
use crate::serde_json::Value;

use super::Policy;
use super::exposure::{Target, exposed_targets};

/// The skill document of `root`: the app, every exposed command with its
/// inputs, the root flags and the settings.
#[must_use]
pub fn skill_document(root: &Node, policy: &Policy) -> String {
    let name = policy.name_of(&root.name);
    let help = root
        .full
        .as_ref()
        .map(|full| full.help.clone())
        .unwrap_or_default();
    let description = help
        .split_once('\n')
        .map_or(help.as_str(), |(first, _)| first)
        .trim()
        .to_string();
    let description = if description.is_empty() {
        name.to_string()
    } else {
        description
    };

    let mut out = String::new();
    out.push_str("---\n");
    out.push_str(&format!("name: {name}\n"));
    out.push_str(&format!("description: {description}\n"));
    out.push_str("---\n\n");
    out.push_str(&format!("# {name}\n\n"));
    if !help.is_empty() {
        out.push_str(&help);
        out.push_str("\n\n");
    }
    out.push_str("## Commands\n\n");
    for target in exposed_targets(root, policy) {
        command(&target, &mut out);
    }
    out.push_str("## Global flags\n\n");
    for row in &global_flags() {
        out.push_str(&format!("- `{}`: {}\n", row.flags, row.help));
    }
    let settings = settings_of(root);
    if !settings.is_empty() {
        out.push_str("\n## Settings\n\n");
        for setting in settings {
            out.push_str(&format!("- {}\n", setting_line(&setting)));
        }
    }
    out.trim_end_matches('\n').to_string() + "\n"
}

/// One command's section: its heading, what it is, and its inputs.
fn command(target: &Target<'_>, out: &mut String) {
    let command = &target.mount.command;
    out.push_str(&format!("### `{}`\n\n", target.path_text()));
    if !command.summary.is_empty() {
        out.push_str(&command.summary);
        out.push_str("\n\n");
    }
    if !command.description.is_empty() {
        out.push_str(&command.description);
        out.push_str("\n\n");
    }
    for param in &command.params {
        out.push_str("- ");
        out.push_str(&input_line(param));
        out.push('\n');
    }
    if !command.params.is_empty() {
        out.push('\n');
    }
}

/// One input as the template writes it: its name, its type, whether it is
/// required, its default, its choices, whether it is secret, and what it is for.
fn input_line(param: &Input) -> String {
    let mut line = format!("`{}`, {}", param.name, param.r#type);
    line.push_str(if param.required {
        ", required"
    } else {
        ", optional"
    });
    if !param.required && !param.default.is_null() {
        line.push_str(&format!(", default {}", backtick(&param.default)));
    }
    if let Some(choices) = &param.choices {
        let listed = choices.iter().map(backtick).collect::<Vec<_>>().join(", ");
        line.push_str(&format!(", choices: {listed}"));
    }
    if param.secret {
        line.push_str(", secret");
    }
    if let Some(help) = &param.help {
        line.push_str(&format!(": {help}"));
    }
    line
}

/// One setting as the template writes it: its name, its type, whether it is
/// secret, and what it is for.
fn setting_line(setting: &SettingBody) -> String {
    let mut line = format!("`{}`, {}", setting.name, setting.r#type);
    if setting.secret {
        line.push_str(", secret");
    }
    if let Some(help) = &setting.help {
        line.push_str(&format!(": {help}"));
    }
    line
}

/// The settings of the document: the root's model's, when it declared one.
fn settings_of(root: &Node) -> Vec<SettingBody> {
    root.settings
        .clone()
        .flatten()
        .map(|body| body.fields)
        .unwrap_or_default()
}

/// A value as Markdown code: the reference's `backtick` filter wraps the
/// value's own spelling, which is Python's.
fn backtick(value: &Value) -> String {
    format!("`{}`", spell(value))
}

/// A JSON value spelled the way Python spells it: `True`, `False`, `None`,
/// a number as it is, a string as itself.
fn spell(value: &Value) -> String {
    match value {
        Value::Null => "None".to_string(),
        Value::Bool(true) => "True".to_string(),
        Value::Bool(false) => "False".to_string(),
        Value::Number(number) => number.to_string(),
        Value::String(text) => text.clone(),
        other => other.to_string(),
    }
}
