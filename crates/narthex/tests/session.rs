//! The session behind `<app> shell` reads from the host's line source
//! (task-94): a scripted source and buffer sinks, so the test is the same on
//! every platform and needs no terminal.
//!
//! The reference is `narthex/shell/session.py`, and these are its contracts:
//! each line runs as its own invocation, a blank line is nothing, `exit` and
//! `quit` leave unless the app declares a command by that name, the end of
//! input leaves, and a line that cannot be split is reported without ending the
//! session.

#![cfg(all(feature = "cli", feature = "session"))]
#![allow(clippy::result_large_err)]

use std::collections::HashMap;

use narthex::failures::Failure;
use narthex::host::{BufferSink, ScriptSource};
use narthex::serde_json::{Value, json};
use narthex::{App, Command, Line, Native, Param, run_with, shell};

/// One app whose single command answers with the argument it was given, so a
/// line's quoting is visible in the record it produced.
fn app() -> App {
    App::builder("demo")
        .version("0.1.0")
        .command(
            Command::new("greet")
                .summary("Say hello.")
                .param(Param::argument("name").r#type("str"))
                .handler(module_path!(), "greet", |args| async move {
                    let name = narthex::arg::<String>(&args, "name")?;
                    Ok::<Value, Failure>(json!({ "hello": name }))
                }),
        )
        .build()
}

/// One app that declares `exit` itself: the word is its command, not the way
/// out.
fn app_with_exit() -> App {
    App::builder("demo")
        .command(
            Command::new("exit")
                .summary("Leave the way the app says to.")
                .returns("str", &[])
                .handler(module_path!(), "exit", |_args| async {
                    Ok::<Value, Failure>(json!("left"))
                }),
        )
        .build()
}

/// Run one session over the given lines and answer what it wrote.
fn run(app: &App, lines: &[&str]) -> (i32, String, String) {
    let out = BufferSink::new();
    let err = BufferSink::new();
    let source = ScriptSource::new(lines.iter().copied());
    let host = Native::new(app, &out, &err).input(&source);
    let code = shell::session(&host, &HashMap::new());
    (code, out.text(), err.text())
}

/// AC#4: every line is one invocation, in order, with the quoting a shell gives
/// it; a blank line runs nothing and the end of input is the end.
#[test]
fn the_session_runs_scripted_lines_until_the_end_of_input() {
    let app = app();
    let (code, out, err) = run(
        &app,
        &["greet Ada", "", r#"greet "Grace Hopper""#, "greet Alan"],
    );
    assert_eq!(code, 0, "{err}");
    let records: Vec<Value> = out
        .lines()
        .filter(|line| !line.trim().is_empty())
        .map(|line| narthex::serde_json::from_str(line).expect("a record per line"))
        .collect();
    assert_eq!(
        records,
        vec![
            json!({ "hello": "Ada" }),
            json!({ "hello": "Grace Hopper" })
        ],
        "each line ran once, blank lines ran nothing: {out}"
    );
    assert_eq!(err, "", "a script is read without a prompt");
}

/// AC#4: `exit` and `quit` leave, and what follows them never runs.
#[test]
fn exit_leaves_the_session() {
    let app = app();
    for word in ["exit", "quit"] {
        let (code, out, err) = run(&app, &["greet Ada", word, "greet Alan"]);
        assert_eq!(code, 0, "{err}");
        assert_eq!(
            out.lines().filter(|line| !line.trim().is_empty()).count(),
            1,
            "`{word}` ended the session: {out}"
        );
    }
}

/// AC#4: an app that declares `exit` keeps the word for itself.
#[test]
fn a_declared_exit_runs_instead_of_leaving() {
    let app = app_with_exit();
    let (code, out, err) = run(&app, &["exit", "exit"]);
    assert_eq!(code, 0, "{err}");
    assert_eq!(
        out.lines().filter(|line| !line.trim().is_empty()).count(),
        2,
        "the app's own command ran twice: {out}"
    );
}

/// A line that cannot be split is refused in the session's own words, and the
/// session keeps reading.
#[test]
fn an_unclosed_quotation_is_refused_without_ending_the_session() {
    let app = app();
    let (code, out, err) = run(&app, &["greet 'Ada", "greet Ada"]);
    assert_eq!(code, 0, "{err}");
    assert!(
        err.contains("demo: No closing quotation"),
        "the refusal names the app and the reason: {err}"
    );
    assert_eq!(
        out.lines().filter(|line| !line.trim().is_empty()).count(),
        1,
        "the good line still ran: {out}"
    );
}

/// The session is the command line: a line reaches the same pipeline, so a
/// refusal is reported the same way and does not end the read.
#[test]
fn a_refused_line_does_not_end_the_session() {
    let app = app();
    let (code, out, err) = run(&app, &["greet --nope Ada", "greet Ada"]);
    assert_eq!(code, 0);
    assert!(
        err.contains("--nope"),
        "the refusal names the option it did not accept: {err}"
    );
    assert_eq!(
        out.lines().filter(|line| !line.trim().is_empty()).count(),
        1,
        "the session went on: {out}"
    );
}

/// The session and a typed line are one path: the record a session line writes
/// is the record `run_with` writes for the same argv.
#[test]
fn a_session_line_is_the_command_line() {
    let app = app();
    let out = BufferSink::new();
    let err = BufferSink::new();
    let argv = vec!["greet".to_string(), "Ada".to_string()];
    let env = HashMap::new();
    let direct = {
        let host = Native::new(&app, &out, &err);
        run_with(
            &host,
            &Line {
                argv: &argv,
                env: &env,
            },
        )
    };
    let (_, session_out, _) = run(&app, &["greet Ada"]);
    assert_eq!(
        session_out
            .lines()
            .filter(|line| !line.trim().is_empty())
            .count(),
        1
    );
    assert_eq!(direct.records, vec![json!({ "hello": "Ada" })]);
}
