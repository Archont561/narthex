//! `<app> __complete` answers the shell (task-94).
//!
//! The completion scripts call the app on TAB and read two things: a directive
//! line -- `:file` or `:none` -- and then one candidate per line as
//! `value<TAB>description`. This test is that conversation, driven through the
//! pipeline the way the script drives it, so what is compared is what a shell
//! receives.
//!
//! The reference is `narthex/shell/complete.py`; the cursor underneath is the
//! core's own (`crates/narthex-core/src/argv/cursor.rs`), which is compared with
//! the Python walk in the core's fixtures.

#![cfg(feature = "cli")]
#![allow(clippy::result_large_err)]

use std::collections::HashMap;

use narthex::failures::Failure;
use narthex::host::BufferSink;
use narthex::serde_json::{Value, json};
use narthex::{App, Command, Line, Native, Param, run_with};

/// One app with a command that takes a choice and a flag, so a name, a flag and
/// a value are all reachable from a half-typed line.
fn app() -> App {
    App::builder("demo")
        .command(
            Command::new("greet")
                .summary("Say hello.")
                .param(Param::option("loud").r#type("bool").help("Shout it."))
                .handler(module_path!(), "greet", |_args| async {
                    Ok::<Value, Failure>(json!("hello"))
                }),
        )
        .command(
            Command::new("shout")
                .summary("Shout.")
                .param(
                    narthex::Param::argument("tone")
                        .r#type("str")
                        .choices(["loud", "soft"]),
                )
                .handler(module_path!(), "shout", |_args| async {
                    Ok::<Value, Failure>(json!("shout"))
                }),
        )
        .build()
}

/// What `<app> __complete <words>` writes.
fn complete(words: &[&str]) -> (i32, String, String) {
    let app = app();
    let out = BufferSink::new();
    let err = BufferSink::new();
    let env: HashMap<String, String> = HashMap::new();
    let host = Native::new(&app, &out, &err).environ(&env);
    let mut argv: Vec<String> = vec!["__complete".to_string()];
    argv.extend(words.iter().map(|word| word.to_string()));
    let report = run_with(
        &host,
        &Line {
            argv: &argv,
            env: &env,
        },
    );
    (report.exit_code, out.text(), err.text())
}

#[test]
fn a_half_typed_name_answers_the_directive_and_the_command() {
    let (code, out, err) = complete(&["gr"]);
    assert_eq!(code, 0, "{err}");
    assert_eq!(out, ":none\ngreet\tSay hello.\n");
    assert_eq!(err, "");
}

#[test]
fn a_half_typed_flag_answers_the_flags_that_match() {
    let (code, out, _) = complete(&["greet", "--lo"]);
    assert_eq!(code, 0);
    assert_eq!(out, ":none\n--loud\tShout it.\n");
}

#[test]
fn the_root_flags_are_offered_with_their_help() {
    let (code, out, _) = complete(&["--"]);
    assert_eq!(code, 0);
    assert!(out.starts_with(":none\n"), "{out}");
    assert!(out.contains("--help\tShow this help and exit.\n"), "{out}");
    assert!(out.contains("--json\tWrite records as NDJSON, one JSON document per line.\n"));
    assert!(out.contains("--version\tPrint the version of the app and exit.\n"));
}

#[test]
fn a_positional_answers_its_choices_with_no_description() {
    let (code, out, _) = complete(&["shout", "l"]);
    assert_eq!(code, 0);
    // A candidate without a description is the value alone, which is the shape
    // the scripts cut on.
    assert_eq!(out, ":none\nloud\n");
}

#[test]
fn a_word_that_completes_nothing_still_answers() {
    let (code, out, err) = complete(&["nothing"]);
    assert_eq!(code, 0, "a half-typed line is not a failure: {err}");
    assert_eq!(out, ":none\n");
}

#[test]
fn an_empty_line_answers_every_name() {
    let (code, out, _) = complete(&[]);
    assert_eq!(code, 0);
    // The service group is a sub-app like any other, so it is offered beside
    // the app's own commands: `shell` completes here because it exists.
    let lines: Vec<&str> = out.lines().collect();
    assert_eq!(lines[0], ":none", "{out}");
    let offered: Vec<&str> = lines
        .iter()
        .skip(1)
        .map(|line| line.split('\t').next().unwrap_or_default())
        .collect();
    assert_eq!(offered, ["greet", "shout", "shell"], "{out}");
}

#[test]
fn a_sub_command_of_the_group_completes_too() {
    let (code, out, _) = complete(&["shell", "completion", "p"]);
    assert_eq!(code, 0);
    assert_eq!(out, ":none\npowershell\n");
}
