//! The session behind `<app> shell` (task-94): one command line per line.
//!
//! The reference is `narthex/shell/session.py`. Each line is split the way a
//! shell splits it and then runs as its own invocation, so it gets the same
//! parsing, prompts, hooks, dependencies and output a line typed on the command
//! line gets. `exit` and `quit` leave, unless the app declares a command by
//! that name, and so does the end of input.
//!
//! The line comes from the host's [`LineSource`] when the host gave one, and
//! from a terminal editor when that source says a person is typing -- the two
//! cases the reference separates as "piped lines run as a script, with no
//! prompt" and "`input()`, so arrow keys walk the session's history and TAB
//! completes from the command tree". `rustyline` is the editor, with default
//! features off so no file-backed history (`home`, `fd-lock`) rides along into
//! a session that lasts one run (doc-32 §2).
//!
//! What the session does not own yet is the prompt of a terminal whose stdout
//! is not one, and TAB completion inside the session; both arrive with the rest
//! of TASK-94, beside the completion scripts that answer from the same cursor.

use std::collections::HashMap;

use narthex_core::host::{Host, LineSource};
use rustyline::DefaultEditor;
use rustyline::error::ReadlineError;

use crate::cli::{Line, Native, run_with};

/// The words that leave the session, unless the app declares them itself.
const LEAVES: [&str; 2] = ["exit", "quit"];

/// Read and run lines until the session ends; the session itself succeeds.
///
/// A command that fails or is refused does not end the session: the reference
/// reports it and goes on reading, which is what a prompt is for.
pub fn session(host: &Native<'_>, env: &HashMap<String, String>) -> i32 {
    let editing = host.stdin().is_some_and(LineSource::editing);
    let prompt = if editing {
        format!("{}> ", name(host))
    } else {
        String::new()
    };
    let mut editor = if editing { terminal() } else { None };
    loop {
        let Some(line) = read(host, editor.as_mut(), &prompt) else {
            break;
        };
        let argv = match words(&line) {
            Ok(argv) => argv,
            Err(message) => {
                let refusal = format!("{}: {message}\n", name(host));
                host.stderr().write(refusal.as_bytes());
                host.stderr().flush();
                continue;
            }
        };
        if argv.is_empty() {
            continue;
        }
        if leaves(host, &argv[0]) {
            break;
        }
        run_with(host, &Line { argv: &argv, env });
    }
    0
}

/// The app's name: what a prompt and a refusal are prefixed with.
fn name(host: &Native<'_>) -> String {
    host.app().document().node.name.clone()
}

/// One line from the terminal editor, or from the host's source.
fn read(host: &Native<'_>, editor: Option<&mut DefaultEditor>, prompt: &str) -> Option<String> {
    if let Some(editor) = editor {
        return match editor.readline(prompt) {
            Ok(line) => Some(line),
            // Ctrl-D and Ctrl-C both end the read; at a prompt the reference
            // only drops the line, which is what leaving the read does here.
            Err(ReadlineError::Eof | ReadlineError::Interrupted) => None,
            Err(error) => {
                let refusal = format!("{error}\n");
                host.stderr().write(refusal.as_bytes());
                host.stderr().flush();
                None
            }
        };
    }
    host.stdin().and_then(|source| source.read_line(prompt))
}

/// The terminal editor, when this process can open one.
///
/// A terminal that cannot be opened is not a reason to stop reading: the
/// session falls back to the source the host gave it.
fn terminal() -> Option<DefaultEditor> {
    DefaultEditor::new().ok()
}

/// True when the word leaves the session rather than running a command.
fn leaves(host: &Native<'_>, word: &str) -> bool {
    if !LEAVES.contains(&word) {
        return false;
    }
    let document = host.app().document();
    let Some(full) = document.node.full.as_ref() else {
        return true;
    };
    let command = full.commands.iter().any(|mount| mount.name == word);
    let app = full.apps.iter().any(|node| node.name == word);
    !command && !app
}

/// Split a line the way a POSIX shell does, as `shlex.split` does in the
/// reference: whitespace separates words, single quotes are literal, double
/// quotes keep whitespace, and a backslash escapes the next character outside
/// single quotes.
fn words(line: &str) -> Result<Vec<String>, String> {
    let mut argv: Vec<String> = Vec::new();
    let mut word = String::new();
    let mut started = false;
    let mut chars = line.chars();
    while let Some(character) = chars.next() {
        match character {
            '\'' => {
                started = true;
                loop {
                    match chars.next() {
                        Some('\'') => break,
                        Some(quoted) => word.push(quoted),
                        None => return Err("No closing quotation".to_string()),
                    }
                }
            }
            '"' => {
                started = true;
                loop {
                    match chars.next() {
                        Some('"') => break,
                        Some('\\') => match chars.next() {
                            Some(escaped) => word.push(escaped),
                            None => return Err("No escaped character".to_string()),
                        },
                        Some(quoted) => word.push(quoted),
                        None => return Err("No closing quotation".to_string()),
                    }
                }
            }
            '\\' => {
                started = true;
                match chars.next() {
                    Some(escaped) => word.push(escaped),
                    None => return Err("No escaped character".to_string()),
                }
            }
            character if character.is_whitespace() => {
                if started {
                    argv.push(std::mem::take(&mut word));
                    started = false;
                }
            }
            other => {
                started = true;
                word.push(other);
            }
        }
    }
    if started {
        argv.push(word);
    }
    Ok(argv)
}

#[cfg(test)]
mod tests {
    use super::words;

    #[test]
    fn a_line_splits_the_way_a_shell_splits_it() {
        assert_eq!(
            words("greet Ada").expect("two words"),
            ["greet".to_string(), "Ada".to_string()]
        );
        assert_eq!(
            words("greet 'Grace Hopper'").expect("one quoted word"),
            ["greet".to_string(), "Grace Hopper".to_string()]
        );
        assert_eq!(
            words(r#"greet "Grace \"Amazing\" Hopper""#).expect("escaped quotes"),
            ["greet".to_string(), "Grace \"Amazing\" Hopper".to_string()]
        );
        assert_eq!(words("   ").expect("nothing"), Vec::<String>::new());
        assert_eq!(
            words("greet ''").expect("an empty word"),
            ["greet".to_string(), String::new()]
        );
    }

    #[test]
    fn an_unclosed_quotation_is_refused() {
        assert_eq!(
            words("greet 'Ada").expect_err("unclosed"),
            "No closing quotation"
        );
    }
}
