//! The process and buffered-testing macros use the same `cli` pipeline.

#![cfg(feature = "cli")]
#![allow(clippy::result_large_err)]

use std::collections::HashMap;

use narthex::failures::Failure;
use narthex::host::BufferSink;
use narthex::serde_json::{Value, json};
use narthex::{App, Application, Command, Line, Native, run_with};

struct Demo;

impl Application for Demo {
    fn app() -> App {
        App::builder("demo")
            .command(
                Command::new("greet").handler(module_path!(), "greet", |_| async {
                    Ok::<Value, Failure>(json!("hi"))
                }),
            )
            .build()
    }
}

/// The same buffered seam without `assert_run!`.
fn direct_outcome(app: &App, argv: &[&str]) -> (i32, Vec<Value>, String, String) {
    let argv: Vec<String> = argv.iter().map(|argument| argument.to_string()).collect();
    let env = HashMap::new();
    let out = BufferSink::new();
    let err = BufferSink::new();
    let host = Native::new(app, &out, &err);
    let report = run_with(
        &host,
        &Line {
            argv: &argv,
            env: &env,
        },
    );
    (report.exit_code, report.records, out.text(), err.text())
}

#[test]
fn assert_run_checks_code_records_and_both_streams() {
    narthex::assert_run!(Demo::app(), ["greet"], 0, vec![json!("hi")], "hi\n", "");

    narthex::assert_run!(
        Demo::app(),
        ["greet"],
        HashMap::new(),
        0,
        vec![json!("hi")],
        "hi\n",
        ""
    );

    let (code, records, out, err) = narthex::assert_run!(&Demo::app(), ["greet"]);
    assert_eq!(code, 0);
    assert_eq!(records, vec![json!("hi")]);
    assert_eq!(out, "hi\n");
    assert_eq!(err, "");

    let (code, records, out, err) = narthex::assert_run!(Demo::app(), ["greet"], HashMap::new());
    assert_eq!(
        (code, records, out, err),
        (0, vec![json!("hi")], "hi\n".to_string(), "".to_string())
    );

    let direct = direct_outcome(&Demo::app(), &["greet"]);
    assert_eq!(
        direct,
        (0, vec![json!("hi")], "hi\n".to_string(), "".to_string())
    );
}

// Defining the entry inside a module checks the expansion without replacing
// the integration test harness's own main function.
mod entry {
    #[allow(dead_code)]
    struct EntryApp;

    impl narthex::Application for EntryApp {
        fn app() -> narthex::App {
            narthex::App::builder("entry").build()
        }
    }

    narthex::cli_main!(EntryApp);
}
