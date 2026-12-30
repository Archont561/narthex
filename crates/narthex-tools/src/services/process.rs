//! Process boundaries for native targets and Cargo project tests.

use narthex::failures::Failure;

use crate::target;

/// Split an `--args` value with shell-like quotes and backslashes. No shell is
/// started; the resulting words are passed directly to the native executable.
pub(crate) fn split_args(text: Option<&str>) -> Result<Vec<String>, Failure> {
    let Some(text) = text else {
        return Ok(Vec::new());
    };
    let mut words = Vec::new();
    let mut word = String::new();
    let mut started = false;
    let mut quote = None;
    let mut escaped = false;
    for character in text.chars() {
        if escaped {
            word.push(character);
            started = true;
            escaped = false;
            continue;
        }
        if character == '\\' && quote != Some('\'') {
            escaped = true;
            started = true;
            continue;
        }
        if let Some(delimiter) = quote {
            if character == delimiter {
                quote = None;
            } else {
                word.push(character);
            }
            started = true;
            continue;
        }
        match character {
            '\'' | '"' => {
                quote = Some(character);
                started = true;
            }
            character if character.is_whitespace() => {
                if started {
                    words.push(std::mem::take(&mut word));
                    started = false;
                }
            }
            _ => {
                word.push(character);
                started = true;
            }
        }
    }
    if escaped {
        return Err(Failure::usage("the argument string ends with a backslash"));
    }
    if quote.is_some() {
        return Err(Failure::usage("the argument string has an unclosed quote"));
    }
    if started {
        words.push(word);
    }
    Ok(words)
}

/// Execute a native target with the requested arguments and inherit its three
/// standard streams. A child status is returned as the command's `SystemExit`.
pub(crate) fn run_native(target_name: &str, args: Option<&str>, path: &str) -> Result<(), Failure> {
    let executable = target::executable(target_name, path)?;
    let args = split_args(args)?;
    let status = std::process::Command::new(&executable)
        .args(args)
        .status()
        .map_err(|error| {
            Failure::internal(format!(
                "cannot execute native target {}: {error}",
                executable.display()
            ))
        })?;
    exit_status(status)
}

/// Run the project's Cargo test suite in `path`.
pub(crate) fn run_tests(args: Option<&str>, path: &str) -> Result<(), Failure> {
    let args = split_args(args)?;
    let directory = target::base(path);
    let status = std::process::Command::new("cargo")
        .current_dir(&directory)
        .arg("test")
        .arg("--quiet")
        .args(args)
        .status()
        .map_err(|error| {
            if error.kind() == std::io::ErrorKind::NotFound {
                Failure::refused("cargo is not installed, so there is no Rust suite to run")
                    .with_hint("install Rust and Cargo")
            } else {
                Failure::internal(format!(
                    "cannot run cargo in {}: {error}",
                    directory.display()
                ))
            }
        })?;
    exit_status(status)?;
    eprintln!("the project's suite passed");
    Ok(())
}

fn exit_status(status: std::process::ExitStatus) -> Result<(), Failure> {
    let code = status.code().unwrap_or(1);
    if code == 0 {
        Ok(())
    } else {
        Err(Failure::exiting(code))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn arguments_keep_quoted_words_together() {
        assert_eq!(
            split_args(Some("hello 'two words' \"three words\"")).unwrap(),
            vec!["hello", "two words", "three words"]
        );
        assert!(split_args(Some("'unclosed")).is_err());
    }
}
