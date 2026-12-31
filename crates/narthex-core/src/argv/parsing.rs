//! What the command under the line gets: the rewrite, the judge that stands
//! in for argparse, and the collection Python's `_collect` words (doc-18 §3,
//! §5).
//!
//! The three steps run in Python's order. `_rewrite` spells the framework's
//! switch syntax the way a parser takes it -- `--force=false` becomes
//! `--no-force`, a `=`-value that is not a boolean is kept aside -- and
//! records where the rest of the line's words stand. The parser then walks
//! the rewritten tokens in order: the command's options take their values,
//! the root flags are counted, the positionals fill in declaration order,
//! and what no one declared is left over; an option given no value refuses
//! here, first, as argparse refuses before anything is collected. `_collect`
//! words the leftovers -- unknown options, the words of the line, the
//! `--set` entries -- and fills the variadic from the rewrite's own words,
//! so a wrapper's tool flags are its words and not its options.
//!
//! No token is rewritten into another's place: the parser consumes the same
//! list the rewrite produced, one index per line word, which is why an index
//! of a leftover and an index of an `off` flag are the same space.

use std::borrow::Cow;
use std::collections::{BTreeMap, HashMap, HashSet};

use serde_json::{Map, Value};

use crate::ir::model::{Descriptor, Input};

use super::Refusal;
use super::bind::Options;
use super::convert;
use super::token::{is_option, partition};
use super::vocab::{self, END_OF_OPTIONS, py_str};

/// What the line is after the rewrite: the tokens a parser takes, and what
/// the framework must still say about them.
pub(crate) struct Prepared {
    pub argv: Vec<String>,
    pub end: Option<usize>,
    pub invalid: Map<String, Value>,
    /// `(line index, flag)` of a required switch spelled false.
    pub off: Option<(usize, String)>,
    /// The rest of the line's words as `(in argv, in the line)`.
    pub words: Vec<(usize, usize)>,
}

/// One input's raw value, as the parser collected it: a single word (last
/// wins), a list of them, or a switch's truth.
pub(crate) enum Raw {
    One(Option<String>),
    Many(Vec<String>),
    Flag(Option<bool>),
}

/// What the parser made of the rewritten tokens.
pub(crate) struct Scratch {
    pub raw: BTreeMap<String, Raw>,
    pub switches: HashSet<String>,
    pub set_entries: Vec<String>,
    pub extras: Vec<(usize, String)>,
}

/// What `_collect` hands the conversion: every given input's raw value, the
/// kept-aside `=`-values of switches, and the root flags.
pub(crate) struct Collected {
    pub raw: BTreeMap<String, Raw>,
    pub invalid: Map<String, Value>,
    pub options: Options,
}

/// The inputs of a command in its declaration order, as Python's
/// `command.positionals` and `command.options` split them.
pub(crate) fn positionals(desc: &Descriptor) -> Vec<&Input> {
    desc.params
        .iter()
        .filter(|param| param.positional)
        .collect()
}

pub(crate) fn options_of(desc: &Descriptor) -> Vec<&Input> {
    desc.params
        .iter()
        .filter(|param| !param.positional)
        .collect()
}

/// True for an input that takes every word left -- `list[…]` and friends,
/// as Python's `is_sequence` reads the annotation.
pub(crate) fn repeatable(param: &Input) -> bool {
    match crate::ir::types::parse(&param.r#type) {
        Ok(crate::ir::types::TypeExpr::Generic { name, args }) => {
            !args.is_empty()
                && matches!(
                    name.as_str(),
                    "list" | "tuple" | "set" | "frozenset" | "Sequence" | "Set" | "Iterable"
                )
        }
        _ => false,
    }
}

/// True for a switch Python declares negatable: a plain `bool` that is not a
/// sequence -- the declaration's `negatable = item is bool and not repeatable`,
/// read back from the IR's type name (the IR itself carries no such field).
pub(crate) fn negatable(param: &Input) -> bool {
    param.r#type == "bool" && !repeatable(param)
}

/// What a refusal about this input calls it: its flag, or `<name>` for a
/// positional (Python's `Input.what`).
pub(crate) fn what(param: &Input) -> String {
    match &param.flag {
        Some(flag) => flag.clone(),
        None => format!("<{}>", param.name),
    }
}

/// True when `name` spells the same flag as `flag`: the same characters, or
/// the same words with dashes for underscores. Python's engine derives
/// `--as-draft` from `as_draft` and answers to both spellings, so the Rust
/// facade derives the same flag and the parser reads either (task-73).
pub(crate) fn spells(name: &str, flag: &str) -> bool {
    name == flag || name.replace('_', "-") == flag.replace('_', "-")
}

/// The token as the command declares it, when it writes a declared flag the
/// other way round: `--as_draft=false` becomes `--as-draft=false`. A root
/// flag, a value, a word and an option the command does not declare are
/// left exactly as the user wrote them -- a refusal quotes what they typed.
fn canonical_token<'a>(desc: &Descriptor, token: &'a str) -> Cow<'a, str> {
    let at = token.find('=');
    let name = match at {
        Some(at) => &token[..at],
        None => token,
    };
    if !name.starts_with("--") {
        return Cow::Borrowed(token);
    }
    let rest = &token[name.len()..];
    for param in options_of(desc) {
        let Some(flag) = param.flag.as_deref() else {
            continue;
        };
        if spells(name, flag) {
            return if name == flag {
                Cow::Borrowed(token)
            } else {
                Cow::Owned(format!("{flag}{rest}"))
            };
        }
        let negative = format!("--no-{}", &flag[2..]);
        if spells(name, &negative) {
            return if name == negative {
                Cow::Borrowed(token)
            } else {
                Cow::Owned(format!("{negative}{rest}"))
            };
        }
    }
    Cow::Borrowed(token)
}

/// The command's own option this spelling names: its flag, or the negative
/// spelling of a switch, and whether that was the positive one.
pub(crate) fn own_switch<'a>(desc: &'a Descriptor, name: &str) -> Option<(&'a Input, bool)> {
    for param in options_of(desc) {
        if !negatable(param) {
            continue;
        }
        let Some(flag) = param.flag.as_deref() else {
            continue;
        };
        if name == flag {
            return Some((param, true));
        }
        if name == format!("--no-{}", &flag[2..]) {
            return Some((param, false));
        }
    }
    None
}

/// The command's own option whose value is the next token: not a switch, so
/// a repeatable counts here too.
fn own_valued<'a>(desc: &'a Descriptor, name: &str) -> Option<&'a Input> {
    options_of(desc)
        .into_iter()
        .find(|param| !negatable(param) && param.flag.as_deref() == Some(name))
}

/// The flags of the command's options, in declaration order: what a
/// misspelled option is suggested against and listed among.
fn option_flags(desc: &Descriptor) -> Vec<String> {
    options_of(desc)
        .into_iter()
        .filter_map(|param| param.flag.clone())
        .collect()
}

/// True for a token argparse would not take as a value or as a positional:
/// it starts with a dash and is neither a negative number nor a lone `-`.
/// The test is argparse's own `-.?\d`-with-literal-dot shape written out --
/// `-5` and `-.5` are values, `-3.0e9`, `-x`, `--json` and `--` are not.
fn optional_looking(token: &str) -> bool {
    token.starts_with('-') && token.len() > 1 && !negative_number(token)
}

/// argparse's negative-number matcher: `-\d+` or `-\d*\.\d+` over the whole
/// token.
fn negative_number(token: &str) -> bool {
    let Some(rest) = token.strip_prefix('-') else {
        return false;
    };
    if rest.is_empty() {
        return false;
    }
    if rest.chars().all(|digit| digit.is_ascii_digit()) {
        return true;
    }
    match rest.find('.') {
        Some(dot) => {
            let (head, tail) = (&rest[..dot], &rest[dot + 1..]);
            !tail.is_empty()
                && head.chars().all(|digit| digit.is_ascii_digit())
                && tail.chars().all(|digit| digit.is_ascii_digit())
        }
        None => false,
    }
}

/// Spell the framework's switch syntax the way a parser takes it (Python's
/// `_rewrite`): `--force=false` becomes `--no-force`, `--force=true` becomes
/// `--force`, and a value that is not a boolean is kept in `invalid` so it
/// does not jump the queue of the other usage errors.
pub(crate) fn rewrite(desc: &Descriptor, tokens: &[String]) -> Prepared {
    // Before anything is read: a declared flag written the other way round
    // is read as declared, so one spelling reaches every comparison below.
    let tokens: Vec<String> = tokens
        .iter()
        .map(|token| canonical_token(desc, token).into_owned())
        .collect();
    let tokens = &tokens[..];
    let mut switches: HashMap<String, &Input> = HashMap::new();
    for param in options_of(desc) {
        if negatable(param) {
            let flag = param.flag.as_deref().expect("an option has a flag");
            switches.insert(flag.to_string(), param);
            switches.insert(format!("--no-{}", &flag[2..]), param);
        }
    }
    let variadic = desc.params.iter().any(|param| param.variadic);
    // The options whose value is the *next* token, and so is not a word of
    // the variadic even though it does not look like a flag. A repeatable is
    // not among them: its value comes one occurrence at a time, and Python's
    // rewrite does not merge it.
    let valued: HashSet<&str> = options_of(desc)
        .iter()
        .filter(|param| !negatable(param) && !repeatable(param))
        .filter_map(|param| param.flag.as_deref())
        .collect();

    let mut expect: Option<&str> = None;
    let mut words: Vec<(usize, usize)> = Vec::new();
    let mut started = false;
    let mut argv: Vec<String> = Vec::new();
    let mut invalid: Map<String, Value> = Map::new();
    let mut end: Option<usize> = None;
    let mut off: Option<(usize, String)> = None;

    for (index, token) in tokens.iter().enumerate() {
        if expect.take().is_some() {
            // The previous token named an option of this command; this one is
            // its value, and a value is never a word of the rest of the line.
            argv.push(token.clone());
            continue;
        }
        if token == END_OF_OPTIONS && end.is_none() {
            end = Some(index);
        } else if end.is_none() && variadic && started {
            // Once the rest of the line has a word, every word after it is
            // one of them -- and so is an option that names nothing, for the
            // wrapper does not know its tool's flags.
            let (name, _, _) = partition(token);
            let own = switches.contains_key(name) || valued.contains(name);
            if !vocab::is_global_name(name) && !own {
                words.push((argv.len(), index));
                argv.push(token.clone());
                continue;
            }
            if valued.contains(token.as_str()) {
                expect = Some(token.as_str());
            }
        } else if end.is_none() {
            let (name, had_equals, value) = partition(token);
            if !had_equals && valued.contains(name) && !vocab::is_global_name(name) {
                expect = Some(name);
            }
            if let Some(param) = switches.get(name) {
                let flag = param.flag.as_deref().expect("an option has a flag");
                invalid.remove(&param.name);
                if had_equals {
                    match convert::scalar(&param.r#type, param.choices.as_deref(), value, flag) {
                        Ok(truth) => {
                            let truth = truth == Value::Bool(true);
                            if truth {
                                argv.push(flag.to_string());
                            } else {
                                argv.push(format!("--no-{}", &flag[2..]));
                            }
                            if param.required && !truth && off.is_none() {
                                off = Some((index, flag.to_string()));
                            }
                        }
                        Err(_) => {
                            invalid.insert(param.name.clone(), Value::String(value.to_string()));
                            argv.push(flag.to_string());
                        }
                    }
                    continue;
                }
                if param.required && name != flag && off.is_none() {
                    off = Some((index, flag.to_string()));
                }
            }
        }
        // The bottom of the loop: a word of the rest of the line is recorded
        // where it stands, and every token reaches the parser exactly once.
        let after_end = end.is_some_and(|end| end < index);
        if variadic && (token != END_OF_OPTIONS || after_end) && (!is_option(token) || after_end) {
            started = true;
            words.push((argv.len(), index));
        }
        argv.push(token.clone());
    }

    Prepared {
        argv,
        end,
        invalid,
        off,
        words,
    }
}

/// The parser that stands in for argparse: one pass over the rewritten
/// tokens, filling the command's own options, the root flags and the
/// positionals, and leaving the rest over for `_collect` to word.
pub(crate) fn parse(desc: &Descriptor, prepared: &Prepared) -> Result<Scratch, Refusal> {
    let mut scratch = Scratch {
        raw: BTreeMap::new(),
        switches: HashSet::new(),
        set_entries: Vec::new(),
        extras: Vec::new(),
    };
    let slots = positionals(desc);
    let mut slot = 0;
    let mut index = 0;
    while index < prepared.argv.len() {
        let token = &prepared.argv[index];
        if prepared.end == Some(index) {
            // The `--` that ends the option region: consumed, a marker.
            index += 1;
            continue;
        }
        let after_end = prepared.end.is_some_and(|end| end < index);
        // Argparse's own option reader decides here, not the tokenizer: a
        // lone `-` is a value to it (`_parse_optional` declines the one-
        // character form), while `-3.0e9` is an option-looking word it does
        // not know (`^-\d+$|^-\d*\.\d+$` never matches an exponent), so the
        // two land on opposite sides of this line from the tokenizer's call.
        if !after_end && optional_looking(token) {
            let (name, had_equals, value) = partition(token);
            if let Some((param, positive)) = own_switch(desc, name) {
                // A switch: the rewrite has already spelled its `=`-forms.
                scratch
                    .raw
                    .insert(param.name.clone(), Raw::Flag(Some(positive)));
                index += 1;
                continue;
            }
            if let Some(param) = own_valued(desc, name) {
                if had_equals {
                    give(&mut scratch, param, value);
                    index += 1;
                    continue;
                }
                match prepared.argv.get(index + 1) {
                    Some(next) if optional_looking(next) => {
                        return Err(Refusal::new(vocab::needs_value(name)));
                    }
                    Some(next) => {
                        give(&mut scratch, param, next);
                        index += 2;
                        continue;
                    }
                    None => return Err(Refusal::new(vocab::needs_value(name))),
                }
            }
            if vocab::GLOBAL_SWITCHES.contains(&name)
                || vocab::GLOBAL_ALIASES
                    .iter()
                    .any(|(alias, _)| *alias == name)
            {
                if had_equals {
                    if name.starts_with("--") {
                        // `_usage` words any long option's ArgumentError as
                        // its needs-value, explicit value included.
                        return Err(Refusal::new(vocab::needs_value(name)));
                    }
                    return Err(Refusal::new(format!(
                        "argument {name}: ignored explicit argument {}",
                        py_str(value),
                    )));
                }
                scratch.switches.insert(vocab::canonical(name).to_string());
                index += 1;
                continue;
            }
            if vocab::GLOBAL_VALUE_FLAGS.contains(&name) {
                if had_equals {
                    scratch.set_entries.push(value.to_string());
                    index += 1;
                    continue;
                }
                match prepared.argv.get(index + 1) {
                    Some(next) if optional_looking(next) => {
                        return Err(Refusal::new(vocab::needs_value(name)));
                    }
                    Some(next) => {
                        scratch.set_entries.push(next.clone());
                        index += 2;
                        continue;
                    }
                    None => return Err(Refusal::new(vocab::needs_value(name))),
                }
            }
            // An option word the command does not declare: left over, for
            // `_collect` to refuse by name.
            scratch.extras.push((index, token.clone()));
            index += 1;
            continue;
        }
        // A positional stream: a token argparse would not read as an option,
        // and every token after the `--` alike.
        if slot < slots.len() {
            let param = slots[slot];
            if param.variadic {
                if !matches!(scratch.raw.get(&param.name), Some(Raw::Many(_))) {
                    scratch
                        .raw
                        .insert(param.name.clone(), Raw::Many(Vec::new()));
                }
                if let Some(Raw::Many(words)) = scratch.raw.get_mut(&param.name) {
                    words.push(token.clone());
                }
            } else {
                scratch
                    .raw
                    .insert(param.name.clone(), Raw::One(Some(token.clone())));
                slot += 1;
            }
        } else {
            scratch.extras.push((index, token.clone()));
        }
        index += 1;
    }
    Ok(scratch)
}

/// One value of a command's own option: a repeatable takes one more, the
/// rest take the word and forget what stood there before.
fn give(scratch: &mut Scratch, param: &Input, value: &str) {
    if repeatable(param) {
        if !matches!(scratch.raw.get(&param.name), Some(Raw::Many(_))) {
            scratch
                .raw
                .insert(param.name.clone(), Raw::Many(Vec::new()));
        }
        if let Some(Raw::Many(words)) = scratch.raw.get_mut(&param.name) {
            words.push(value.to_string());
        }
    } else {
        scratch
            .raw
            .insert(param.name.clone(), Raw::One(Some(value.to_string())));
    }
}

/// Collect the rewritten line against its command: the leftovers worded, the
/// `--set` entries parsed, the rest of the line filled from the rewrite's
/// own words. Raises the first refusal of the parser's queue: an unknown
/// option by lowest index, then a word no input could be, then a malformed
/// `--set`.
pub(crate) fn collect(desc: &Descriptor, tokens: &[String]) -> Result<Collected, Refusal> {
    let prepared = rewrite(desc, tokens);
    let scratch = parse(desc, &prepared)?;
    let spelled: HashMap<usize, usize> = prepared.words.iter().copied().collect();

    let mut words: Vec<String> = Vec::new();
    let mut scan: Vec<(usize, String)> = Vec::new();
    for (at, token) in &scratch.extras {
        if prepared.end == Some(*at) {
            continue;
        }
        if spelled.contains_key(at) {
            words.push(token.clone());
            continue;
        }
        if prepared.end.is_some_and(|end| end < *at) {
            // After `--` nothing is an option: what the parser left is a
            // word of the rest of the line, wherever the line spelled it.
            words.push(token.clone());
            continue;
        }
        if is_option(token) {
            let (name, _, _) = partition(token);
            scan.push((*at, vocab::unknown_option_here(&option_flags(desc), name)));
            continue;
        }
        words.push(token.clone());
    }
    if let Some((at, flag)) = &prepared.off {
        scan.push((*at, format!("{flag} is required and cannot be false")));
    }
    if !scan.is_empty() {
        scan.sort();
        return Err(Refusal::new(scan[0].1.clone()));
    }

    let variadic = desc.params.iter().find(|param| param.variadic);
    if !words.is_empty() && variadic.is_none() {
        let secret: Vec<String> = desc
            .params
            .iter()
            .filter(|param| param.secret && param.flag.is_some())
            .filter_map(|param| param.flag.clone())
            .collect();
        return Err(Refusal::new(vocab::unexpected(&secret, &words[0])));
    }

    let mut overrides: Map<String, Value> = Map::new();
    for entry in &scratch.set_entries {
        let (key, had_equals, value) = partition(entry);
        if !had_equals || key.is_empty() {
            return Err(Refusal::new(format!(
                "--set needs key=value, not {}",
                py_str(entry),
            )));
        }
        overrides.insert(key.to_string(), Value::String(value.to_string()));
    }

    let mut raw = scratch.raw;
    if let Some(param) = variadic {
        // The words the line spelled for the variadic, in the order it
        // spelled them: the rewrite's own record, restored from the line.
        let filled: Vec<String> = prepared
            .words
            .iter()
            .map(|(_, line)| tokens[*line].clone())
            .collect();
        raw.insert(param.name.clone(), Raw::Many(filled));
    }

    let options = Options {
        json: scratch.switches.contains("--json"),
        table: scratch.switches.contains("--table"),
        dry_run: scratch.switches.contains("--dry-run"),
        no_input: scratch.switches.contains("--no-input"),
        yes: scratch.switches.contains("--yes"),
        debug: scratch.switches.contains("--debug"),
        no_color: scratch.switches.contains("--no-color"),
        overrides,
    };
    Ok(Collected {
        raw,
        invalid: prepared.invalid,
        options,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ir::model::{Descriptor, Input, Return};

    /// One command with one option, the way the facade builds it.
    fn app_with(flag: &str) -> Descriptor {
        let bare = flag.trim_start_matches("--");
        let bare = bare.trim_start_matches("no-");
        let param = Input {
            kind: "input".to_string(),
            name: bare.replace('-', "_"),
            r#type: "bool".to_string(),
            positional: false,
            flag: Some(flag.to_string()),
            required: false,
            default: Value::Null,
            choices: None,
            help: None,
            prompt: None,
            secret: false,
            env: None,
            declared: "Option".to_string(),
            variadic: false,
        };
        Descriptor {
            kind: "command".to_string(),
            name: "go".to_string(),
            summary: String::new(),
            description: String::new(),
            returns: Return {
                kind: "return".to_string(),
                r#type: None,
                qualnames: Vec::new(),
            },
            mcp: None,
            builtin: false,
            context: false,
            params: vec![param],
            depends: Vec::new(),
            module: None,
            qualname: None,
            file: None,
            line: None,
            source: None,
            problems: Vec::new(),
        }
    }

    #[test]
    fn both_spellings_name_the_same_flag() {
        let desc = app_with("--as-draft");
        let canonical = |token: &str| canonical_token(&desc, token).into_owned();
        assert_eq!(canonical("--as-draft"), "--as-draft");
        assert_eq!(canonical("--as_draft"), "--as-draft");
        assert_eq!(canonical("--as_draft=false"), "--as-draft=false");
        assert_eq!(canonical("--no-as_draft"), "--no-as-draft");
        // A word, a root flag and an option the command does not declare keep
        // the spelling the user typed: a refusal has to quote it.
        assert_eq!(canonical("as_draft"), "as_draft");
        assert_eq!(canonical("--json"), "--json");
        assert_eq!(canonical("--other_flag"), "--other_flag");
    }
}
