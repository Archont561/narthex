//! The `shell` group in Rust (task-94): the completion scripts, the scripts
//! that install them, and the session behind `<app> shell`.
//!
//! The reference is `packages/narthex/src/narthex/shell/`, and the face is the
//! same in both: `shell completion <shell>` prints one script, `shell
//! completions <directory>` writes all of them and a README, `shell install`
//! and `shell uninstall` put one script where the shell loads it, and `shell`
//! with no sub-command reads command lines until `exit`, `quit` or the end of
//! input.
//!
//! Two things decide the shape. A completion script is compared by a shell,
//! not by a reader, so [`kind`] and [`script`] render the reference's own
//! templates byte for byte and `conformance/shell/scripts.json` holds the
//! bytes the Python service prints. And a session is a stream, so its lines
//! come from the host's [`LineSource`] rather than from the process's stdin:
//! piped lines run as a script with no prompt, and a person gets a terminal
//! editor, which is the reference's two cases as one seam.
//!
//! The session lives behind the `session` feature, because it is the one part
//! that needs a terminal editor (`rustyline`, default features off: no file
//! backed history rides along into a session that lasts one run, doc-32 §2).

use std::collections::HashMap;

use narthex_core::host::{Host, LineSource};

use crate::cli::{Line, Native, run_with};

pub(crate) mod command;
pub(crate) mod script;

pub mod kind;

pub use kind::Kind;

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
    let mut editor = if editing { terminal() } else { None };
    while let Some(line) = read(host, editor.as_mut(), &prompt) {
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
pub(crate) fn name(host: &Native<'_>) -> String {
    host.app().document().node.name.clone()
}

/// One line from the terminal editor, or from the host's source.
#[cfg(feature = "session")]
fn read(
    host: &Native<'_>,
    editor: Option<&mut rustyline::DefaultEditor>,
    prompt: &str,
) -> Option<String> {
    use rustyline::error::ReadlineError;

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
#[cfg(feature = "session")]
fn terminal() -> Option<rustyline::DefaultEditor> {
    rustyline::DefaultEditor::new().ok()
}

/// The README of a directory of completion scripts, built over a fixed
/// environment: the unit test's view of [`kind::readme`].
#[cfg(test)]
fn readme_for_tests(app: &str) -> String {
    let home = std::path::Path::new("/home/ada");
    let mut env = HashMap::new();
    env.insert("HOME".to_string(), home.display().to_string());
    kind::readme(app, &env, home)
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
    use super::readme_for_tests;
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

    #[test]
    fn the_readme_names_every_script_and_where_it_goes() {
        let readme = readme_for_tests("myapp");
        assert!(
            readme.starts_with(
                "# Shell completion for myapp\n\nGenerated by `myapp shell completions <dir>`."
            ),
            "{readme}"
        );
        for shell in ["bash", "zsh", "fish", "powershell"] {
            assert!(readme.contains(&format!("## {shell}: `")), "{readme}");
        }
        assert!(readme.ends_with(". <dir>/myapp.ps1`\n"), "{readme}");
    }
}
