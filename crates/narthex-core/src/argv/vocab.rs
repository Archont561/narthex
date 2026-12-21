//! The words the walk and the parser agree on, and the refusals they word.

use super::suggest::near;

/// Python's `repr()` of a plain string: what the refusals quote words with.
pub(crate) fn py_str(text: &str) -> String {
    crate::ir::error::python_repr(&serde_json::Value::String(text.to_string()))
}

/// The end-of-options marker: later words can only be values, not switches.
pub const END_OF_OPTIONS: &str = "--";
/// The one root word read before anything is parsed: it never reaches a command.
pub const VERSION_FLAG: &str = "--version";
/// The flags that ask for the help of the node they stand under.
pub const HELP_FLAGS: [&str; 2] = ["--help", "-h"];

/// The root switches, each accepted before, between and after the command words.
pub const GLOBAL_SWITCHES: [&str; 8] = [
    "--help",
    "--json",
    "--table",
    "--dry-run",
    "--no-input",
    "--yes",
    "--debug",
    "--no-color",
];

/// Short spellings of root switches, and the switch each spells.
pub const GLOBAL_ALIASES: [(&str, &str); 2] = [("-h", "--help"), ("-y", "--yes")];

/// Root flags that take a value; they may be repeated.
pub const GLOBAL_VALUE_FLAGS: [&str; 1] = ["--set"];

/// The switches an option written before the command word is most often a
/// misspelling of: the root's own, in the order Python collects them.
const NEAR: [&str; 12] = [
    "--help",
    "--json",
    "--table",
    "--dry-run",
    "--no-input",
    "--yes",
    "--debug",
    "--no-color",
    "--version",
    "-h",
    "-y",
    "--set",
];

/// `invoice_id` -> `Invoice id`: the last resort for a prompt label
/// (Python's `humanize` — first letter up, the rest down, underscores and
/// dashes as spaces).
pub fn humanize(name: &str) -> String {
    let words = name.replace(['_', '-'], " ");
    let mut characters = words.chars();
    match characters.next() {
        None => String::new(),
        Some(first) => {
            let mut result = first.to_uppercase().to_string();
            result.push_str(&characters.as_str().to_lowercase());
            result
        }
    }
}

/// True for a flag of the framework itself, name or alias: a switch, the
/// version word, or a root flag that takes a value.
pub fn is_global_name(name: &str) -> bool {
    name == VERSION_FLAG
        || HELP_FLAGS.contains(&name)
        || GLOBAL_SWITCHES.contains(&name)
        || GLOBAL_ALIASES.iter().any(|(alias, _)| *alias == name)
        || GLOBAL_VALUE_FLAGS.contains(&name)
}

/// The switch `name` spells: an alias is its long form, anything else itself.
pub fn canonical(name: &str) -> &str {
    for (alias, long) in GLOBAL_ALIASES {
        if alias == name {
            return long;
        }
    }
    name
}

/// What to say about an option the run does not have: the root flag it nearly
/// is, or where root flags stand.
pub fn unknown_option(name: &str) -> String {
    match near(name, &NEAR, 0.75) {
        Some(close) => format!("unknown option {name}; did you mean {close}?"),
        None => format!(
            "unknown option {name}; the root flags are listed in --help, \
             and a command's own options go after its name"
        ),
    }
}

/// What to say about an option this command does not have: the one it nearly
/// is, or where root flags stand.
pub fn unknown_option_here(flags: &[String], name: &str) -> String {
    if let Some(close) = near(name, flags, 0.75) {
        return format!("unknown option {name}; did you mean {close}?");
    }
    if name.starts_with("--") && near(name, &NEAR, 0.75).is_some() {
        return unknown_option(name);
    }
    let listing = if flags.is_empty() {
        String::new()
    } else {
        format!("; this command's options are {}", flags.join(", "))
    };
    format!(
        "unknown option {name}{listing}; the root flags are listed in --help, \
         and a command's own options go after its name"
    )
}

/// What to say about a word that names no command: the node, the word, and
/// what it nearly was. Commands and sub-apps alike are suggested.
pub fn unknown_command(path: &[String], name: &str, under: &[String]) -> String {
    let hint = match near(name, under, 0.75) {
        Some(close) => format!("; did you mean {}?", py_str(&close)),
        None => String::new(),
    };
    format!(
        "unknown command {} under {}{}",
        py_str(name),
        path.join(" "),
        hint
    )
}

/// What to say about a word that is no input of the command: its text, unless
/// the command has a secret input -- then the word is not echoed (§9).
pub fn unexpected(secret_flags: &[String], word: &str) -> String {
    if secret_flags.is_empty() || word.is_empty() {
        return format!("unexpected argument {}", py_str(word));
    }
    format!(
        "unexpected argument; a value given on its own belongs after the flag that takes it ({})",
        secret_flags.join(", ")
    )
}

/// What to say when an option was given no value.
pub fn needs_value(flag: &str) -> String {
    format!("option {flag} needs a value")
}
