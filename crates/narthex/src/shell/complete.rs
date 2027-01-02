//! Shell completion in Rust (task-94): what a half-typed line completes to.
//!
//! The reference is `narthex/shell/complete.py`, and the contract is the one
//! the scripts speak: `<app> __complete <words...>` prints a directive line --
//! `:file` when the shell should offer file names too, `:none` when it should
//! not -- and then one candidate per line as `value<TAB>description`. The words
//! are everything after the command name, the last of them the one being typed,
//! which may be empty.
//!
//! The cursor is the core's: [`narthex_core::argv::cursor`] walks the same
//! grammar an executed line walks and says what the last word is -- a command
//! name, a flag, or the value of a named input. This module turns that answer
//! into candidates, and nothing here raises: a half-typed line is not the place
//! for an error, so a line with nothing to offer offers nothing.

use narthex_core::argv::{CursorKind, cursor};
use narthex_core::host::Host;
use narthex_core::ir::model::{Descriptor, Input, Node};

/// The directive that lets the shell offer file names beside the candidates.
pub const FILE: &str = ":file";
/// The directive that stops the shell from falling back to file names.
pub const NONE: &str = ":none";

/// The root flags, as `--help` lists them: the reference's `ROOT_FLAGS`, in its
/// order, which is the order the parser reads them in.
pub const ROOT_FLAGS: [(&str, &str); 12] = [
    ("-h", "Show this help and exit."),
    ("--help", "Show this help and exit."),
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
    ("-y", "Answer every confirmation with yes."),
    ("--yes", "Answer every confirmation with yes."),
    ("--set", "Override one setting; may be repeated."),
    ("--debug", "Print a traceback when a command fails."),
    ("--no-color", "Write no ANSI styles."),
    ("--version", "Print the version of the app and exit."),
];

/// What a half-typed line completes to: the candidates as `(value,
/// description)` pairs, and the directive that tells the shell what to do with
/// them.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Completion {
    /// One candidate per line the shell can offer.
    pub candidates: Vec<(String, String)>,
    /// [`FILE`] or [`NONE`], printed as the answer's first line.
    pub directive: &'static str,
}

impl Completion {
    /// Nothing to offer, and no file names either: the directive a shell that
    /// would otherwise fall back to files is stopped by.
    fn nothing() -> Completion {
        Completion {
            candidates: Vec::new(),
            directive: NONE,
        }
    }
}

/// What `words` complete to. `words` are the tokens after the command name,
/// ending with the one being typed, which may be empty.
pub fn complete(root: &Node, words: &[String]) -> Completion {
    let standing = cursor(root, words);
    let at = at_path(root, &standing.path);
    if standing.kind == CursorKind::Value
        && let Some(param) = standing
            .input
            .as_deref()
            .and_then(|name| input_named(&at, name))
    {
        let mut out = values(param, &standing.prefix);
        if let Some(flag) = &standing.flag {
            out = out
                .into_iter()
                .map(|(value, description)| (format!("{flag}={value}"), description))
                .collect();
        } else if param.positional {
            // An app that is also a command offers both: what is under it, and
            // what it takes itself.
            out = names(&at, &standing.prefix)
                .into_iter()
                .chain(out)
                .collect();
        }
        out = clean(out);
        // File names are for when the app offers nothing itself: a shell
        // cannot show both at once.
        let directive = if out.is_empty() && is_path(&param.r#type) {
            FILE
        } else {
            NONE
        };
        return Completion {
            candidates: out,
            directive,
        };
    }
    let out = match standing.kind {
        CursorKind::Flag => flags(&at, &standing.prefix),
        CursorKind::Name => names(&at, &standing.prefix),
        // A word that completes nothing, and a value whose input the node does
        // not declare.
        _ => return Completion::nothing(),
    };
    Completion {
        candidates: clean(out),
        directive: NONE,
    }
}

/// Write the directive and the candidates to the host's stdout. It always
/// succeeds: a completion is never a failure.
pub fn line(host: &dyn Host, root: &Node, words: &[String]) -> i32 {
    let found = complete(root, words);
    let mut text = String::new();
    text.push_str(found.directive);
    text.push('\n');
    for (value, description) in &found.candidates {
        if description.is_empty() {
            text.push_str(value);
        } else {
            text.push_str(&format!("{value}\t{description}"));
        }
        text.push('\n');
    }
    let out = host.stdout();
    out.write(text.as_bytes());
    out.flush();
    0
}

/// Where the cursor stands: the app node it is under, and the command whose
/// inputs and flags belong to it.
///
/// A path may end at a command rather than at an app, and a command has no
/// children of its own: that is `node: None`, and the reason a half-typed word
/// after a command's name completes values rather than names.
struct At<'a> {
    node: Option<&'a Node>,
    command: Option<&'a Descriptor>,
}

/// The place a cursor's path names, from the root down.
fn at_path<'a>(root: &'a Node, path: &[String]) -> At<'a> {
    let mut at = At {
        node: Some(root),
        command: descriptor(root),
    };
    for name in path.iter().skip(1) {
        let Some(node) = at.node else {
            break;
        };
        let Some(full) = node.full.as_ref() else {
            break;
        };
        if let Some(mount) = full.commands.iter().find(|mount| &mount.name == name) {
            at = At {
                node: None,
                command: Some(&mount.command),
            };
        } else if let Some(child) = full.apps.iter().find(|child| &child.name == name) {
            at = At {
                node: Some(child),
                command: descriptor(child),
            };
        } else {
            break;
        }
    }
    at
}

/// The descriptor of a node's own command, when it has one.
fn descriptor(node: &Node) -> Option<&Descriptor> {
    node.full.as_ref()?.command.as_ref()
}

/// The input of the standing command that `name` declares.
fn input_named<'a>(at: &At<'a>, name: &str) -> Option<&'a Input> {
    at.command?.params.iter().find(|param| param.name == name)
}

/// The commands and sub-apps the cursor can name: those under the app it is in,
/// which for a command is none.
fn names(at: &At<'_>, prefix: &str) -> Vec<(String, String)> {
    let Some(full) = at.node.and_then(|node| node.full.as_ref()) else {
        return Vec::new();
    };
    let mut out: Vec<(String, String)> = full
        .commands
        .iter()
        .filter(|mount| mount.name.starts_with(prefix))
        .map(|mount| (mount.name.clone(), mount.command.summary.clone()))
        .collect();
    out.extend(
        full.apps
            .iter()
            .filter(|child| child.name.starts_with(prefix))
            .map(|child| {
                (
                    child.name.clone(),
                    child
                        .full
                        .as_ref()
                        .map(|body| body.help.clone())
                        .unwrap_or_default(),
                )
            }),
    );
    out
}

/// The flags of the standing command and the root flags that start with
/// `prefix`.
fn flags(at: &At<'_>, prefix: &str) -> Vec<(String, String)> {
    let mut out: Vec<(String, String)> = Vec::new();
    if let Some(command) = at.command {
        for param in &command.params {
            let Some(flag) = param.flag.as_ref() else {
                continue;
            };
            if flag.starts_with(prefix) {
                out.push((flag.clone(), param.help.clone().unwrap_or_default()));
            }
        }
    }
    out.extend(
        ROOT_FLAGS
            .iter()
            .filter(|(flag, _)| flag.starts_with(prefix))
            .map(|(flag, help)| (flag.to_string(), help.to_string())),
    );
    out
}

/// The values of `param` that start with `prefix`: what its choices offer.
fn values(param: &Input, prefix: &str) -> Vec<(String, String)> {
    param
        .choices
        .iter()
        .flatten()
        .map(|choice| match choice {
            narthex_core::serde_json::Value::String(text) => text.clone(),
            other => other.to_string(),
        })
        .filter(|choice| choice.starts_with(prefix))
        .map(|choice| (choice, String::new()))
        .collect()
}

/// The pairs a shell can be given: one line per candidate, with its description
/// on the same line. A value a shell cannot type as one word is dropped, a
/// description keeps its line, and a value offered twice is offered once.
fn clean(pairs: Vec<(String, String)>) -> Vec<(String, String)> {
    let mut out: Vec<(String, String)> = Vec::new();
    for (value, description) in pairs {
        if value.is_empty()
            || value.contains(['\t', '\r', '\n'])
            || out.iter().any(|(seen, _)| seen == &value)
        {
            continue;
        }
        out.push((value, description.replace(['\t', '\r', '\n'], " ")));
    }
    out
}

/// True for an input whose value is a path, which is when the shell is offered
/// file names: `Path`, `pathlib.Path`, and the same inside a sequence or an
/// optional.
fn is_path(type_text: &str) -> bool {
    type_text
        .split(|character: char| !character.is_alphanumeric() && character != '_')
        .any(|word| word == "Path" || word == "PurePath")
}

#[cfg(test)]
mod tests {
    use super::*;
    use narthex_core::ir::read::document as read_document;

    /// One document with two commands: a flag, a positional, a choice and a
    /// path, which is the whole of what the completer reads.
    const FIXTURE: &str = r#"
    {
      "ir": 1, "kind": "app", "name": "demo", "help": "A demo.", "mcp": null,
      "hooks": [], "renderers": [], "command": null, "apps": [], "problems": [],
      "settings": null,
      "commands": [
        {"kind": "command", "name": "greet", "command": {
          "kind": "command", "name": "greet", "summary": "Say hello.",
          "description": "", "mcp": null, "builtin": false, "context": false,
          "depends": [], "module": "demo", "qualname": "greet", "problems": [],
          "returns": {"kind": "return", "type": "str", "qualnames": []},
          "params": [
            {"kind": "input", "name": "loud", "type": "bool", "positional": false,
             "flag": "--loud", "required": false, "default": false, "choices": null,
             "help": "Shout it.", "prompt": null, "secret": false, "env": null,
             "declared": "Option", "variadic": false},
            {"kind": "input", "name": "name", "type": "str", "positional": true,
             "flag": null, "required": true, "default": null, "choices": null,
             "help": null, "prompt": null, "secret": false, "env": null,
             "declared": "Argument", "variadic": false}
          ]}},
        {"kind": "command", "name": "shout", "command": {
          "kind": "command", "name": "shout", "summary": "Shout.",
          "description": "", "mcp": null, "builtin": false, "context": false,
          "depends": [], "module": "demo", "qualname": "shout", "problems": [],
          "returns": {"kind": "return", "type": "str", "qualnames": []},
          "params": [
            {"kind": "input", "name": "tone", "type": "str", "positional": true,
             "flag": null, "required": true, "default": null,
             "choices": ["loud", "soft"], "help": null, "prompt": null,
             "secret": false, "env": null, "declared": "Argument", "variadic": false},
            {"kind": "input", "name": "file", "type": "Path", "positional": true,
             "flag": null, "required": false, "default": null, "choices": null,
             "help": null, "prompt": null, "secret": false, "env": null,
             "declared": "Argument", "variadic": false}
          ]}}
      ]
    }
    "#;

    pub(super) fn document() -> Node {
        read_document(narthex_core::serde_json::from_str(FIXTURE).expect("JSON"))
            .expect("a document")
            .node
    }

    #[test]
    fn a_half_typed_name_completes_to_the_commands_under_it() {
        let root = document();
        let found = complete(&root, &["gr".to_string()]);
        assert_eq!(
            found.candidates,
            [("greet".to_string(), "Say hello.".to_string())]
        );
        assert_eq!(found.directive, NONE);
    }

    #[test]
    fn a_half_typed_flag_completes_to_the_flags_that_match() {
        let root = document();
        let found = complete(&root, &["greet".to_string(), "--l".to_string()]);
        assert_eq!(
            found.candidates,
            [("--loud".to_string(), "Shout it.".to_string())]
        );
    }

    #[test]
    fn the_root_flags_are_offered_beside_the_commands_own() {
        let root = document();
        let found = complete(&root, &["--".to_string()]);
        let offered: Vec<&str> = found
            .candidates
            .iter()
            .map(|(value, _)| value.as_str())
            .collect();
        assert!(offered.contains(&"--help"), "{offered:?}");
        assert!(offered.contains(&"--json"), "{offered:?}");
        assert!(offered.contains(&"--version"), "{offered:?}");
    }

    #[test]
    fn a_positional_completes_to_its_choices() {
        let root = document();
        let found = complete(&root, &["shout".to_string(), "l".to_string()]);
        assert_eq!(found.candidates, [("loud".to_string(), String::new())]);
    }

    #[test]
    fn a_path_input_lets_the_shell_offer_file_names() {
        let root = document();
        // `shout loud` fills the first positional, so the next word is the
        // path; nothing is offered for it, which is when `:file` is said.
        let found = complete(
            &root,
            &["shout".to_string(), "loud".to_string(), String::new()],
        );
        assert_eq!(found.candidates, Vec::new());
        assert_eq!(found.directive, FILE);
    }

    #[test]
    fn a_word_that_completes_nothing_says_so() {
        let root = document();
        let found = complete(&root, &["nothing".to_string()]);
        assert_eq!(found, Completion::nothing());
    }
}
