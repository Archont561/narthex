//! Where a command line points: the walk over the words, and the root flags
//! it steps over (doc-18 §2; the Python `runtime.argv.selection` half this was
//! ported from was deleted by task-71 once the parity window closed).
//!
//! The walk takes command words and steps over the root flags, wherever they
//! stand, so `myapp --json invoice list --state open` is the same command
//! line as `myapp invoice list --state open --json`. An option that is
//! neither a root flag nor one the command under the node declares ends it,
//! and `resolve` refuses it by name.

use crate::ir::model::{Descriptor, Mount, Node};

use serde_json::{Map, Value};

use super::bind::Options;
use super::token::{is_option, partition};
use super::vocab::{self, END_OF_OPTIONS};

/// Where the tokens lead: the node they name, the tokens its own command
/// parses, whether a help flag asked, and what the walk could not take.
#[derive(Debug)]
pub struct Walk<'a> {
    pub node: Nav<'a>,
    pub tokens: Vec<String>,
    pub help: bool,
    pub stuck: Option<String>,
}

/// A place on the tree the walk can stand: a node with its path, or a mounted
/// command with the path it hangs at. A mount has no children of its own, so
/// the walk never steps past one.
#[derive(Debug, Clone)]
pub enum Nav<'a> {
    Node(&'a Node, Vec<String>),
    Mount(&'a Mount, Vec<String>),
}

impl<'a> Nav<'a> {
    /// The walk starts at the root, whose path is its own name.
    pub fn root(node: &'a Node) -> Nav<'a> {
        Nav::Node(node, vec![node.name.clone()])
    }

    /// The path from the app to here, as the refusals spell it.
    pub fn path(&self) -> &[String] {
        match self {
            Nav::Node(_, path) | Nav::Mount(_, path) => path,
        }
    }

    /// The declaration under here, when the node names a command of its own
    /// or is one. The `Node` inside is the tree's own borrow, so the answer
    /// outlives this call and the walk can move on.
    pub fn command(&self) -> Option<&'a Descriptor> {
        match self {
            Nav::Node(node, _) => {
                let node: &'a Node = node;
                node.full.as_ref().and_then(|full| full.command.as_ref())
            }
            Nav::Mount(mount, _) => Some(&mount.command),
        }
    }

    /// The child this word names: a sub-app first, then a command, as Python
    /// looks them up.
    pub(crate) fn child(&self, word: &str) -> Option<Nav<'a>> {
        match self {
            Nav::Node(node, path) => {
                let node: &'a Node = node;
                let full = node.full.as_ref()?;
                if let Some(app) = full.apps.iter().find(|app| app.name == word) {
                    let mut child_path = path.clone();
                    child_path.push(app.name.clone());
                    return Some(Nav::Node(app, child_path));
                }
                let mount = full.commands.iter().find(|mount| mount.name == word)?;
                let mut child_path = path.clone();
                child_path.push(mount.name.clone());
                Some(Nav::Mount(mount, child_path))
            }
            Nav::Mount(_, _) => None,
        }
    }

    /// The words under here -- commands and sub-apps alike -- as a suggestion
    /// is drawn from them.
    pub fn under(&self) -> Vec<String> {
        match self {
            Nav::Node(node, _) => match &node.full {
                Some(full) => full
                    .commands
                    .iter()
                    .map(|mount| mount.name.clone())
                    .chain(full.apps.iter().map(|app| app.name.clone()))
                    .collect(),
                None => Vec::new(),
            },
            Nav::Mount(_, _) => Vec::new(),
        }
    }
}

/// Find the node `tokens` name, without raising for a line that names
/// nothing: the completion walk's `last` mode is task-43, and this is the
/// raising path's own `stop_at_help=true, last=false` walk, exactly as
/// Python's `resolve` calls it.
pub fn walk<'a>(root: &'a Node, tokens: &[String]) -> Walk<'a> {
    let mut node = Nav::root(root);
    let mut index = 0;
    let mut flags: Vec<String> = Vec::new();
    while index < tokens.len() {
        let token = &tokens[index];
        if token == END_OF_OPTIONS {
            break;
        }
        if vocab::HELP_FLAGS.contains(&token.as_str()) || token == vocab::VERSION_FLAG {
            // A help flag asks for the help of where it stands, wherever it
            // stands; `resolve` words the rest of the line as asked.
            return Walk {
                node,
                tokens: Vec::new(),
                help: true,
                stuck: None,
            };
        }
        if is_option(token) {
            let (name, had_equals, _) = partition(token);
            let is_switch = vocab::GLOBAL_SWITCHES.contains(&name)
                || vocab::GLOBAL_ALIASES
                    .iter()
                    .any(|(alias, _)| *alias == name);
            if is_switch {
                flags.push(token.clone());
                index += 1;
                continue;
            }
            if vocab::GLOBAL_VALUE_FLAGS.contains(&name) {
                flags.push(token.clone());
                if !had_equals && index + 1 < tokens.len() {
                    flags.push(tokens[index + 1].clone());
                    index += 2;
                } else {
                    index += 1;
                }
                continue;
            }
            if node.command().is_some() {
                // What follows is the command's input, and the command's own
                // inputs are for the parser to judge.
                break;
            }
            return Walk {
                node,
                tokens: Vec::new(),
                help: false,
                stuck: Some(name.to_string()),
            };
        }
        if let Some(child) = node.child(token) {
            node = child;
            index += 1;
            continue;
        }
        if node.command().is_none() {
            // The node the walk reached: what a suggestion is drawn from.
            return Walk {
                node,
                tokens: Vec::new(),
                help: false,
                stuck: Some(token.clone()),
            };
        }
        break;
    }
    let mut handoff = flags;
    handoff.extend_from_slice(&tokens[index..]);
    Walk {
        node,
        tokens: handoff,
        help: false,
        stuck: None,
    }
}

/// True for a line that asked for help: a help flag before the `--` that
/// ends the option region, wherever it stands.
pub fn wants_help(tokens: &[String]) -> bool {
    for token in tokens {
        if token == END_OF_OPTIONS {
            return false;
        }
        if vocab::HELP_FLAGS.contains(&token.as_str()) {
            return true;
        }
    }
    false
}

/// The root flags among `tokens`, without parsing: what the error report
/// needs when parsing failed (Python's `options_in`).
///
/// A switch is recognized wherever it stands; `--set key=value` collects
/// the overrides the settings stage would later refuse or apply; `--` ends
/// the region, and after it a word is a word.
pub fn options_in(tokens: &[String]) -> Options {
    let mut switches: Vec<&str> = Vec::new();
    let mut overrides = Map::new();
    let mut index = 0;
    while index < tokens.len() {
        let token = &tokens[index];
        if token == END_OF_OPTIONS {
            break;
        }
        let (name, had_equals, value) = partition(token);
        let flag = vocab::canonical(name);
        if vocab::GLOBAL_SWITCHES.contains(&flag) {
            if !switches.contains(&flag) {
                switches.push(flag);
            }
        } else if vocab::GLOBAL_VALUE_FLAGS.contains(&flag) {
            let mut value = value;
            if !had_equals && index + 1 < tokens.len() {
                index += 1;
                value = &tokens[index];
            }
            let (key, has_value, text) = partition(value);
            if has_value && !key.is_empty() {
                overrides.insert(key.to_string(), Value::String(text.to_string()));
            }
        }
        index += 1;
    }
    Options {
        json: switches.contains(&"--json"),
        table: switches.contains(&"--table"),
        dry_run: switches.contains(&"--dry-run"),
        no_input: switches.contains(&"--no-input"),
        yes: switches.contains(&"--yes"),
        debug: switches.contains(&"--debug"),
        no_color: switches.contains(&"--no-color"),
        overrides,
    }
}
