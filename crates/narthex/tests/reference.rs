//! The suite over the facade (task-35 AC#3): the reference apps,
//! declared with the builder, run through `run_with` and judged against
//! the answers Python's engine produced — every byte: the document the
//! declarations assemble, the exit code, the records, both streams, and
//! the trace of what crossed.
//!
//! Two more cases stand beside the suite: `run` as a subprocess answers
//! with its process's own exit status (AC#2), and a hand expansion of
//! what `#[app]` will generate declares the same document the builder
//! declares (AC#4).

// A `Failure` travels by value through every Result these bodies answer
// with — the same reason narthex-core and the facade allow it crate-wide.
#![cfg(feature = "cli")]
#![allow(clippy::result_large_err)]

mod support;

use std::collections::HashMap;
use std::env::consts::EXE_SUFFIX;
use std::path::MAIN_SEPARATOR;

use narthex::failures::Failure;
use narthex::host::{BufferSink, Capabilities};
use narthex::serde_json::{Value, from_str, to_string_pretty, to_value};
use narthex::{Application, Line, Native, run_with};

use support::{app_for, trace};

/// The locations Python's inspect recorded beside each declaration,
/// which a Rust author has none of: the documents are the same without
/// them, so both sides lose them before they are compared.
fn strip(value: &Value) -> Value {
    match value {
        Value::Object(map) => Value::Object(
            map.iter()
                .filter(|(key, _)| !matches!(key.as_str(), "file" | "line" | "source"))
                .map(|(key, value)| (key.clone(), strip(value)))
                .collect(),
        ),
        Value::Array(items) => Value::Array(items.iter().map(strip).collect()),
        other => other.clone(),
    }
}

/// One line of failure detail straight to the Actions annotation
/// channel: the gate's tail window keeps only the lines around the
/// command's own summary, so a workflow command is the one place a
/// panic's message is guaranteed to surface.
fn announce(message: &str) {
    if std::env::var_os("GITHUB_ACTIONS").is_some() {
        let encoded = message
            .replace('%', "%25")
            .replace('\r', "%0D")
            .replace('\n', "%0A");
        println!("::error title=task-35 reference::{encoded}");
    }
    eprintln!("{message}");
}

/// Run one test body and, if it panics, carry the payload where the
/// gate's annotation window can still see it: the window keeps nine of
/// the last fifteen lines, and a bare detail sits outside that nine —
/// six lines of runway behind it shift it into view.
fn guarded(context: &str, body: impl FnOnce()) {
    let outcome = std::panic::catch_unwind(std::panic::AssertUnwindSafe(body));
    if let Err(payload) = outcome {
        let detail = payload
            .downcast_ref::<String>()
            .cloned()
            .or_else(|| payload.downcast_ref::<&str>().map(|text| text.to_string()))
            .unwrap_or_else(|| "a non-string panic".to_string());
        eprintln!("task-35 {context}: {detail}");
        for runway in 0..6 {
            eprintln!("task-35 {context}: runway {runway}");
        }
        panic!("task-35 {context}: {detail}");
    }
}

/// Every case the reference produced, replayed over the app the builder
/// declares for it: one loop, five assertions, and a diagnostic that
/// prints the whole outcome when a byte disagrees.
#[test]
fn the_reference_suite_passes_over_the_builder() {
    guarded("suite", || {
        let suite: Value = from_str(include_str!(
            "../../narthex-core/tests/fixtures/pipeline/cases.json"
        ))
        .expect("the fixtures parse");
        let cases = suite
            .get("cases")
            .and_then(Value::as_array)
            .expect("a list of cases");
        assert!(!cases.is_empty(), "the pipeline fixtures are there");

        for case in cases {
            let name = case
                .get("name")
                .and_then(Value::as_str)
                .unwrap_or("<unnamed>");
            let trace = trace();
            let app = app_for(name, &trace);

            let argv: Vec<String> = case
                .get("argv")
                .and_then(Value::as_array)
                .map(|argv| {
                    argv.iter()
                        .map(|token| token.as_str().expect("a token").to_owned())
                        .collect()
                })
                .unwrap_or_default();
            let env: HashMap<String, String> = case
                .get("env")
                .and_then(Value::as_object)
                .map(|env| {
                    env.iter()
                        .map(|(key, value)| {
                            (
                                key.clone(),
                                value.as_str().expect("an environment value").to_owned(),
                            )
                        })
                        .collect()
                })
                .unwrap_or_default();

            // The scripted host the fixtures run on: its terminal facts,
            // and the answers a person would give — the asker logging its
            // question to the trace the way the reference's host does.
            let script = case.get("host").cloned().unwrap_or(Value::Null);
            let caps = Capabilities {
                width: script.get("width").and_then(Value::as_u64).unwrap_or(80) as usize,
                color: false,
                tty: script.get("tty").and_then(Value::as_bool).unwrap_or(false),
                unicode: true,
                interactive: script
                    .get("interactive")
                    .and_then(Value::as_bool)
                    .unwrap_or(false),
                cancelled: false,
            };
            let answers: Vec<(String, Value)> = script
                .get("answers")
                .and_then(Value::as_array)
                .map(|answers| {
                    answers
                        .iter()
                        .map(|answer| {
                            (
                                answer
                                    .get("label")
                                    .and_then(Value::as_str)
                                    .expect("the answer's label")
                                    .to_owned(),
                                answer.get("value").cloned().unwrap_or(Value::Null),
                            )
                        })
                        .collect()
                })
                .unwrap_or_default();

            let out = BufferSink::new();
            let err = BufferSink::new();
            let asked = trace.clone();
            let host = Native::new(&app, &out, &err)
                .caps(caps)
                .answer(move |question| {
                    for (label, value) in &answers {
                        if label == &question.label {
                            asked
                                .lock()
                                .expect("the trace is not poisoned")
                                .push(format!("ask {}", question.label));
                            return Ok(value.clone());
                        }
                    }
                    Err(Failure::internal(format!(
                        "no scripted answer for {:?}",
                        question.label
                    )))
                });

            let report = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
                run_with(
                    &host,
                    &Line {
                        argv: &argv,
                        env: &env,
                    },
                )
            }))
            .unwrap_or_else(|panic| {
                let detail = panic
                    .downcast_ref::<String>()
                    .cloned()
                    .or_else(|| panic.downcast_ref::<&str>().map(|text| text.to_string()))
                    .unwrap_or_else(|| "a non-string panic".to_string());
                announce(&format!("{name}: the run panicked: {detail}"));
                panic!("the run for {name} panicked: {detail}");
            });
            let trace = std::mem::take(&mut *trace.lock().expect("the trace is not poisoned"));

            let expected = case.get("expected").expect("the expectations");
            let want_exit = expected
                .get("exit_code")
                .and_then(Value::as_i64)
                .unwrap_or(-1);
            let want_records = expected.get("records").cloned().unwrap_or(Value::Null);
            let want_stdout = expected.get("stdout").and_then(Value::as_str).unwrap_or("");
            let want_stderr = expected.get("stderr").and_then(Value::as_str).unwrap_or("");
            let want_trace: Vec<String> = expected
                .get("trace")
                .and_then(Value::as_array)
                .map(|lines| {
                    lines
                        .iter()
                        .map(|line| line.as_str().expect("a trace line").to_owned())
                        .collect()
                })
                .unwrap_or_default();
            let got_records = to_value(&report.records).expect("records serialize");
            let got_document = strip(&app.document().to_value());
            let want_document = strip(case.get("document").expect("the document"));

            // Diagnostic: the annotation window keeps only the tail of the
            // output, so a passing case stays silent and the failing one
            // prints its whole outcome beside the asserts' own messages.
            if i64::from(report.exit_code) != want_exit
                || got_records != want_records
                || out.text() != want_stdout
                || err.text() != want_stderr
                || trace != want_trace
                || got_document != want_document
            {
                announce(&format!(
                    "{name}: exit={} want {want_exit}; stdout={:?} want {want_stdout:?}; \
                 stderr={:?} want {want_stderr:?}; trace={trace:?} want {want_trace:?}; \
                 records {} want {want_records:?}; document {}",
                    report.exit_code,
                    out.text(),
                    err.text(),
                    if got_records == want_records {
                        "ok"
                    } else {
                        "DIFFERS"
                    },
                    if got_document == want_document {
                        "ok"
                    } else {
                        "DIFFERS"
                    },
                ));
                eprintln!(
                    "=== {name}: exit={} records={:?} stdout={:?} stderr={:?} trace={trace:?}",
                    report.exit_code,
                    report.records,
                    out.text(),
                    err.text(),
                );
                eprintln!(
                    "--- document got:\n{}\n--- document want:\n{}",
                    to_string_pretty(&got_document).expect("the document serialises"),
                    to_string_pretty(&want_document).expect("the document serialises"),
                );
            }
            assert_eq!(i64::from(report.exit_code), want_exit, "{name}: exit code");
            assert_eq!(got_records, want_records, "{name}: records");
            assert_eq!(out.text(), want_stdout, "{name}: stdout");
            assert_eq!(err.text(), want_stderr, "{name}: stderr");
            assert_eq!(trace, want_trace, "{name}: trace");
            assert_eq!(got_document, want_document, "{name}: document");
        }
    });
}

/// The process entry answers with its own exit status (AC#2): the
/// example runs a command and leaves 0, and a line nothing admits is
/// refused with 2 — `run`'s `ExitCode` crossing into the process.
#[test]
fn run_answers_with_the_process_exit_status() {
    guarded("smoke", || {
        let target =
            std::env::var("CARGO_TARGET_DIR").unwrap_or_else(|_| "../../target".to_string());
        let mut binary = std::path::PathBuf::from(target);
        binary.push("debug");
        binary.push(format!("examples{MAIN_SEPARATOR}smoke{EXE_SUFFIX}"));

        let smoke = |args: &[&str]| {
            std::process::Command::new(&binary)
                .args(args)
                .output()
                .unwrap_or_else(|error| {
                    announce(&format!("smoke cannot run {binary:?}: {error}"));
                    panic!("the smoke example at {binary:?} runs: {error}");
                })
        };

        let greeted = smoke(&["greet"]);
        if greeted.status.code() != Some(0)
            || String::from_utf8_lossy(&greeted.stdout) != "hi\n"
            || !greeted.stderr.is_empty()
        {
            announce(&format!(
                "smoke greet: code={:?} stdout={:?} stderr={:?} at {:?}",
                greeted.status.code(),
                String::from_utf8_lossy(&greeted.stdout),
                String::from_utf8_lossy(&greeted.stderr),
                binary,
            ));
        }
        assert_eq!(greeted.status.code(), Some(0), "smoke greet exits 0");
        assert_eq!(
            String::from_utf8_lossy(&greeted.stdout),
            "hi\n",
            "smoke greet writes its record"
        );
        assert!(
            greeted.stderr.is_empty(),
            "smoke greet writes nothing to stderr"
        );

        let refused = smoke(&["fly"]);
        if refused.status.code() != Some(2)
            || !String::from_utf8_lossy(&refused.stderr).contains("unknown command 'fly'")
        {
            announce(&format!(
                "smoke fly: code={:?} stderr={:?}",
                refused.status.code(),
                String::from_utf8_lossy(&refused.stderr),
            ));
        }
        assert_eq!(refused.status.code(), Some(2), "an unknown line exits 2");
        assert!(
            String::from_utf8_lossy(&refused.stderr).contains("unknown command 'fly'"),
            "the refusal names the command: {:?}",
            String::from_utf8_lossy(&refused.stderr)
        );
    });
}

/// What `#[app]` expands to (task-36): the declarations as builder
/// calls, one function each — the expansion target task-35 names,
/// spelled here by hand and asserted to declare the document the
/// chained builder declares.
mod expanded {
    use narthex::{App, Application, Builder, Command};

    /// The struct `#[app]` would decorate (task-36).
    pub struct HelpApp;

    /// The whole expansion: the `Application` impl whose body is the
    /// builder's calls, one function per declaration.
    impl Application for HelpApp {
        fn app() -> App {
            App::builder("demo")
                .version("")
                .command(show())
                .include(tools())
                .build()
        }
    }

    fn show() -> Command {
        Command::new("show")
            .summary("Show one thing.")
            .returns("str", &[])
            .handler("pipeline_fixtures", "show_handler", |_| async {
                Ok(narthex::serde_json::json!("shown"))
            })
    }

    /// A nested `#[app]` expands to the child builder `include` takes.
    fn tools() -> Builder {
        App::builder("tools").command(go())
    }

    fn go() -> Command {
        Command::new("go")
            .summary("Go one place.")
            .returns("str", &[])
            .handler("pipeline_fixtures", "go_handler", |_| async {
                Ok(narthex::serde_json::json!("went"))
            })
    }
}

/// The builder is the target of the macro expansion (AC#4): the hand
/// expansion and the chained builder declare one document, and the
/// document answers `--help`.
#[test]
fn the_builder_is_what_the_macros_expand_to() {
    guarded("help", || {
        let direct = app_for("help-asked", &trace());
        let expanded_app = <expanded::HelpApp as Application>::app();
        // The expansion records where each command is written (task-97) and the
        // hand-built app sits somewhere else in this file, so the two documents
        // are compared as declarations: without the provenance keys.
        let got_document = strip(&direct.document().to_value());
        let want_document = strip(&expanded_app.document().to_value());
        if got_document != want_document {
            let got = to_string_pretty(&got_document).expect("the document serialises");
            let want = to_string_pretty(&want_document).expect("the document serialises");
            let clip = |text: &str| text.lines().take(40).collect::<Vec<_>>().join("\n");
            announce(&format!(
                "expansion differs: got {} want {}",
                clip(&got),
                clip(&want),
            ));
        }
        assert_eq!(
            strip(&direct.document().to_value()),
            strip(&expanded_app.document().to_value()),
            "the expansion and the chain declare one document"
        );

        let out = BufferSink::new();
        let err = BufferSink::new();
        let host = Native::new(&direct, &out, &err);
        let help = run_with(
            &host,
            &Line {
                argv: &["--help".to_string()],
                env: &HashMap::new(),
            },
        );
        if help.exit_code != 0
            || !out.text().starts_with("usage: demo <command> [options]")
            || !err.text().is_empty()
        {
            announce(&format!(
                "help: exit={} stdout={:?} stderr={:?}",
                help.exit_code,
                out.text(),
                err.text(),
            ));
        }
        assert_eq!(help.exit_code, 0, "--help exits 0");
        assert!(
            out.text().starts_with("usage: demo <command> [options]"),
            "the usage line: {:?}",
            out.text()
        );
        assert!(err.text().is_empty(), "--help writes nothing to stderr");
    });
}
