//! Completion's cursor: the same walk and parser probe as an executed line,
//! but with the word still being typed kept separate.  Nothing here raises
//! for a half-typed line; a refusal simply means there is nothing to offer.

use crate::ir::model::{Descriptor, Input, Node};

use super::parsing::{self, Raw};
use super::token::{is_option, partition};
use super::vocab;
use super::walk::Nav;

const SENTINEL: &str = "\0narthex-cursor\0";

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum CursorKind {
    Name,
    Flag,
    Value,
    None,
}

impl CursorKind {
    pub fn as_str(self) -> &'static str {
        match self {
            CursorKind::Name => "name",
            CursorKind::Flag => "flag",
            CursorKind::Value => "value",
            CursorKind::None => "none",
        }
    }
}

/// The native half of a completion cursor.  Python resolves `path` and
/// `input` back to its live declarations for callbacks and rendering.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Cursor {
    pub kind: CursorKind,
    pub path: Vec<String>,
    pub prefix: String,
    pub input: Option<String>,
    pub flag: Option<String>,
}

struct LastWalk<'a> {
    node: Nav<'a>,
    tokens: Vec<String>,
    stuck: Option<String>,
    open: bool,
}

fn remainder(flags: &[String], tokens: &[String]) -> Vec<String> {
    let mut out = flags.to_vec();
    out.extend_from_slice(tokens);
    out
}

/// Look ahead past an option that may belong to a command named later on the
/// line.  This is the completion walk's `last=true` branch in Python.
fn ahead_walk<'a>(
    root: &'a Node,
    tokens: &[String],
    start: usize,
    flags: &[String],
) -> (Nav<'a>, Vec<String>) {
    let rest = &tokens[start + 1..];
    let mut node = Nav::root(root);
    let mut named: Vec<usize> = Vec::new();
    for (index, token) in rest.iter().enumerate() {
        if token == vocab::END_OF_OPTIONS {
            break;
        }
        if is_option(token) {
            continue;
        }
        let Some(child) = node.child(token) else {
            break;
        };
        node = child;
        named.push(index);
    }
    if named.is_empty() {
        return (Nav::root(root), remainder(flags, &tokens[start..]));
    }
    let mut out = flags.to_vec();
    out.push(tokens[start].clone());
    for (index, token) in rest.iter().enumerate() {
        if !named.contains(&index) {
            out.push(token.clone());
        }
    }
    (node, out)
}

/// Walk all but the word being typed, retaining an unresolved option and a
/// root value flag that is still waiting for its value.
fn walk_last<'a>(root: &'a Node, tokens: &[String]) -> LastWalk<'a> {
    let mut node = Nav::root(root);
    let mut ahead = node.clone();
    let mut index = 0;
    let mut flags: Vec<String> = Vec::new();
    let mut open = false;
    while index < tokens.len() {
        let token = &tokens[index];
        if token == vocab::END_OF_OPTIONS {
            break;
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
                    open = !had_equals;
                }
                continue;
            }
            if node.command().is_some() {
                break;
            }
            let (ahead_node, ahead_tokens) = ahead_walk(root, tokens, index, &flags);
            return LastWalk {
                node: ahead_node,
                tokens: ahead_tokens,
                stuck: Some(name.to_string()),
                open,
            };
        }
        if let Some(child) = node.child(token) {
            node = child;
            ahead = node.clone();
            index += 1;
            continue;
        }
        if node.command().is_none() {
            return LastWalk {
                node,
                tokens: remainder(&flags, &tokens[index..]),
                stuck: Some(token.clone()),
                open,
            };
        }
        break;
    }
    // `ahead` is intentionally updated with each named child.  It matters
    // when an option was skipped before the command word.
    let _ = ahead;
    LastWalk {
        node,
        tokens: remainder(&flags, &tokens[index..]),
        stuck: None,
        open,
    }
}

fn option_of<'a>(desc: Option<&'a Descriptor>, name: &str) -> Option<&'a Input> {
    let desc = desc?;
    desc.params.iter().find(|param| {
        if param.positional {
            return false;
        }
        if param.flag.as_deref() == Some(name) {
            return true;
        }
        parsing::negatable(param)
            && param
                .flag
                .as_deref()
                .is_some_and(|flag| name == format!("--no-{}", &flag[2..]))
    })
}

fn none(path: Vec<String>, prefix: String) -> Cursor {
    Cursor {
        kind: CursorKind::None,
        path,
        prefix,
        input: None,
        flag: None,
    }
}

fn holding<'a>(desc: &'a Descriptor, scratch: &parsing::Scratch) -> Option<&'a Input> {
    desc.params
        .iter()
        .find(|param| match scratch.raw.get(&param.name) {
            Some(Raw::One(Some(word))) => word.as_str() == SENTINEL,
            Some(Raw::Many(words)) => words.iter().any(|word| word.as_str() == SENTINEL),
            _ => false,
        })
}

/// What the last word of `words` completes.  The input is the final empty or
/// partial word; all preceding words are parsed with the native grammar.
pub fn cursor(root: &Node, words: &[String]) -> Cursor {
    let current = words.last().map(String::as_str).unwrap_or("");
    let walked = walk_last(
        root,
        words.get(..words.len().saturating_sub(1)).unwrap_or(&[]),
    );
    let path = walked.node.path().to_vec();
    if walked.stuck.as_deref().is_some_and(|word| !is_option(word)) || walked.open {
        return none(path, current.to_string());
    }
    let desc = walked.node.command();
    if is_option(current)
        && !walked
            .tokens
            .iter()
            .any(|token| token == vocab::END_OF_OPTIONS)
    {
        let (name, had_equals, value) = partition(current);
        if !had_equals {
            return Cursor {
                kind: CursorKind::Flag,
                path,
                prefix: current.to_string(),
                input: None,
                flag: None,
            };
        }
        let Some(param) = option_of(desc, name) else {
            return Cursor {
                kind: CursorKind::None,
                path,
                prefix: value.to_string(),
                input: None,
                flag: Some(name.to_string()),
            };
        };
        if parsing::negatable(param) {
            return Cursor {
                kind: CursorKind::None,
                path,
                prefix: value.to_string(),
                input: None,
                flag: Some(name.to_string()),
            };
        }
        return Cursor {
            kind: CursorKind::Value,
            path,
            prefix: value.to_string(),
            input: Some(param.name.clone()),
            flag: Some(name.to_string()),
        };
    }
    let Some(desc) = desc else {
        return Cursor {
            kind: CursorKind::Name,
            path,
            prefix: current.to_string(),
            input: None,
            flag: None,
        };
    };
    let mut probe_tokens = walked.tokens.clone();
    probe_tokens.push(SENTINEL.to_string());
    let prepared = parsing::rewrite(desc, &probe_tokens);
    let Ok(scratch) = parsing::parse(desc, &prepared) else {
        return none(path, current.to_string());
    };
    if scratch.extras.iter().any(|(_, token)| is_option(token))
        || scratch
            .set_entries
            .iter()
            .any(|entry| entry.as_str() == SENTINEL)
    {
        return none(path, current.to_string());
    }
    if let Some(param) = holding(desc, &scratch) {
        return Cursor {
            kind: CursorKind::Value,
            path,
            prefix: current.to_string(),
            input: Some(param.name.clone()),
            flag: None,
        };
    }
    Cursor {
        kind: CursorKind::Name,
        path,
        prefix: current.to_string(),
        input: None,
        flag: None,
    }
}
