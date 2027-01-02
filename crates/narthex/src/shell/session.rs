//! The session behind `<app> shell`: one command line per line (task-94).
//!
//! The reference is `narthex/shell/session.py`, and the cases are its two: a
//! person at a prompt, where the line comes from a terminal editor so arrow
//! keys walk the history, and piped lines, which run as a script with no
//! prompt and no editor. Both read through the host's
//! [`LineSource`](narthex_core::host::LineSource), which is why the session is
//! deterministic in a test and why a session may be run over any stream.
//!
//! `rustyline` is the editor, with default features off: no file-backed
//! history and no directory resolution ride along into a session that lasts one
//! run (doc-32 §2).

use std::collections::HashMap;

use narthex_core::host::{Host, LineSource};

use crate::cli::{Line, Native, run_with};

use super::editor::Tree;

/// The words that leave the session, unless the app declares them itself.
const LEAVES: [&str; 2] = ["exit", "quit"];

/// Read and run lines until the session ends; the session itself succeeds.
///
/// A command that fails or is refused does not end the session: the reference
/// reports it and goes on reading, which is what a prompt is for.
#[cfg(feature = "session")]
pub fn session(host: &Native<'_>, env: &HashMap<String, String>) -> i32 {
    let editing = host.stdin().is_some_and(LineSource::editing);
    let prompt = if editing {
        format!("{}> ", name(host))
    } else {
        String::new()
    };
    let mut editor = if editing {
        terminal(&host.app().document().node)
    } else {
        None
    };
    loop {
        let line = match read(host, editor.as_mut(), &prompt) {
            Reading::Line(line) => line,
            // Ctrl-C at a prompt drops the line being typed, as the reference
            // does, and the session goes on reading.
            Reading::Interrupted => continue,
            Reading::Ended => break,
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

/// What one read answered: a line, an interrupt that drops the line, or the
/// end of input.
#[cfg(feature = "session")]
enum Reading {
    /// The line the person typed, or the next line of the script.
    Line(String),
    /// Ctrl-C: the line is dropped and the session keeps reading.
    Interrupted,
    /// Ctrl-D, and the end of a piped script.
    Ended,
}

/// One line from the terminal editor, or from the host's source.
#[cfg(feature = "session")]
fn read(host: &Native<'_>, editor: Option<&mut Editor>, prompt: &str) -> Reading {
    use rustyline::error::ReadlineError;

    if let Some(editor) = editor {
        return match editor.readline(prompt) {
            Ok(line) => Reading::Line(line),
            Err(ReadlineError::Interrupted) => Reading::Interrupted,
            Err(ReadlineError::Eof) => Reading::Ended,
            Err(error) => {
                let refusal = format!("{error}\n");
                host.stderr().write(refusal.as_bytes());
                host.stderr().flush();
                Reading::Ended
            }
        };
    }
    match host.stdin().and_then(|source| source.read_line(prompt)) {
        Some(line) => Reading::Line(line),
        None => Reading::Ended,
    }
}

/// The terminal editor the session reads with, when this process can open one.
///
/// A terminal that cannot be opened is not a reason to stop reading: the
/// session falls back to the source the host gave it. The editor completes
/// from the same document the command line binds against, so TAB offers what
/// `<app> __complete` would print (task-94).
#[cfg(feature = "session")]
fn terminal(page: &narthex_core::ir::model::Node) -> Option<Editor> {
    let mut editor = Editor::new().ok()?;
    editor.set_helper(Some(Tree::new(page.clone())));
    Some(editor)
}

/// The line editor the session reads with: `readline`'s counterpart, and the
/// one type that carries the completer.
#[cfg(feature = "session")]
type Editor = rustyline::Editor<Tree, rustyline::history::DefaultHistory>;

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
pub(super) fn words(line: &str) -> Result<Vec<String>, String> {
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
