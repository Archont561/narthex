//! The `shell` group answers the bytes the Python service answers (task-94).
//!
//! `conformance/shell/scripts.json` is the reference rendering: the Python
//! service's own templates, its own file names and its own idea of where each
//! shell loads a script. This test is the other half. It renders every script
//! with the Rust host, asks it for each shell's file name, path and next steps,
//! and compares them with the file byte for byte -- and then runs the commands
//! themselves through the pipeline, so what is compared is what a user gets
//! rather than what a function returns.
//!
//! The applications in the file include one whose function name differs from
//! the command it is typed as (`invoice-demo` becomes `_invoice_demo`), because
//! a single-word name would let a wrong substitution pass.

#![cfg(feature = "cli")]

use std::collections::HashMap;
use std::path::PathBuf;

use narthex::host::BufferSink;
use narthex::serde_json::{Value, json};
use narthex::shell::Kind;
use narthex::shell::kind::{self, readme};
use narthex::{App, Line, Native, run_with};

/// The rendering both faces are held to.
const REFERENCE: &str = include_str!("../../../conformance/shell/scripts.json");

/// The file, parsed.
fn reference() -> Value {
    narthex::serde_json::from_str(REFERENCE).expect("the reference rendering is JSON")
}

/// The environment the reference's paths are built from.
fn environment(reference: &Value) -> HashMap<String, String> {
    let mut env = HashMap::new();
    for (name, value) in reference["environment"]
        .as_object()
        .expect("an environment")
    {
        env.insert(name.clone(), value.as_str().expect("a string").to_string());
    }
    env
}

/// The home the reference's paths are built from.
fn home(reference: &Value) -> PathBuf {
    PathBuf::from(reference["home"].as_str().expect("a home"))
}

/// Every application in the file, with its record.
fn apps(reference: &Value) -> Vec<(String, Value)> {
    reference["apps"]
        .as_object()
        .expect("applications")
        .iter()
        .map(|(app, record)| (app.clone(), record.clone()))
        .collect()
}

#[test]
fn every_script_is_the_bytes_the_reference_renders() {
    let reference = reference();
    for (app, record) in apps(&reference) {
        for kind in Kind::ALL {
            let rendered = kind.script(&app);
            let expected = record["scripts"][kind.name()].as_str().expect("a script");
            assert_eq!(
                rendered,
                expected,
                "{app}'s {} script differs from the reference",
                kind.name()
            );
        }
    }
}

#[test]
fn the_readme_names_every_script_the_way_the_reference_does() {
    let reference = reference();
    let env = environment(&reference);
    let home = home(&reference);
    for (app, record) in apps(&reference) {
        assert_eq!(
            readme(&app, &env, &home),
            record["readme"].as_str().expect("a readme"),
            "{app}'s README differs from the reference"
        );
    }
}

#[test]
fn each_shell_names_and_places_its_script_the_way_the_reference_does() {
    let reference = reference();
    let env = environment(&reference);
    let home = home(&reference);
    for (app, record) in apps(&reference) {
        for (index, kind) in Kind::ALL.iter().enumerate() {
            let shell = &record["shells"][index];
            assert_eq!(shell["name"].as_str(), Some(kind.name()));
            assert_eq!(
                kind.filename(&app),
                shell["filename"].as_str().expect("a file name")
            );
            let target = kind.default_path(&app, &env, &home);
            assert_eq!(
                target.display().to_string(),
                shell["path"].as_str().expect("a path"),
                "{app}'s {} path differs from the reference",
                kind.name()
            );
            let expected: Vec<String> = shell["next_steps"]
                .as_array()
                .expect("steps")
                .iter()
                .map(|step| step.as_str().expect("a step").to_string())
                .collect();
            assert_eq!(kind.next_steps(&target), expected);
        }
    }
}

/// One run of a line against an app named `name`, with no terminal of its own
/// and the environment the line carries rather than the process's.
fn run(name: &str, argv: &[&str]) -> (i32, String, String) {
    let env: HashMap<String, String> = HashMap::new();
    run_with_env(name, argv, &env)
}

/// The same run over an explicit environment: `$SHELL` and `$HOME` are what a
/// body reads, so a test that needs neither passes an empty map.
fn run_with_env(name: &str, argv: &[&str], env: &HashMap<String, String>) -> (i32, String, String) {
    let app: App = App::builder(name).build();
    let out = BufferSink::new();
    let err = BufferSink::new();
    let host = Native::new(&app, &out, &err).environ(env);
    let words: Vec<String> = argv.iter().map(|word| word.to_string()).collect();
    let report = run_with(&host, &Line { argv: &words, env });
    (report.exit_code, out.text(), err.text())
}

#[test]
fn the_command_prints_the_script_the_reference_renders() {
    let reference = reference();
    for (app, record) in apps(&reference) {
        for kind in Kind::ALL {
            let (code, out, err) = run(&app, &["shell", "completion", kind.name()]);
            assert_eq!(code, 0, "{app} shell completion {}: {err}", kind.name());
            assert_eq!(
                out,
                record["scripts"][kind.name()].as_str().expect("a script"),
                "{app} shell completion {} printed something else",
                kind.name()
            );
            assert_eq!(err, "");
        }
    }
}

#[test]
fn a_shell_that_cannot_be_detected_is_refused_with_the_reason() {
    let (code, out, err) = run("demo", &["shell", "install"]);
    assert_eq!(code, 2, "{err}");
    assert_eq!(out, "");
    assert!(
        err.contains("cannot tell which shell to use from SHELL=(unset)"),
        "{err}"
    );
    assert!(
        err.contains("pass --shell bash, zsh, fish, powershell"),
        "{err}"
    );
}

#[test]
fn a_shell_without_programmable_completion_is_refused() {
    // The document declares the four names as choices, so the binder refuses
    // before the body is reached; the body's own refusal is the reference's
    // wording, which `Kind::parse` answers with.
    let (code, _, err) = run("demo", &["shell", "completion", "sh"]);
    assert_ne!(code, 0, "sh has no script to write");
    assert!(err.contains("sh"), "{err}");
}

#[test]
fn install_writes_the_script_and_says_what_to_do_with_it() {
    let directory = std::env::temp_dir().join(format!("narthex-shell-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&directory);
    std::fs::create_dir_all(&directory).expect("a directory to write in");
    let target = directory.join("demo.bash");
    let shown = target.display().to_string();

    let (code, out, err) = run(
        "demo",
        &["shell", "install", "--shell", "bash", "--path", &shown],
    );
    assert_eq!(code, 0, "{err}");
    assert_eq!(
        std::fs::read_to_string(&target).expect("the script"),
        Kind::Bash.script("demo")
    );
    let steps = format!(
        "bash-completion loads {shown} by itself; start a new shell.\n\
         Without that package, add this to ~/.bashrc: source {shown}\n"
    );
    assert!(out.starts_with(&steps), "the next steps come first:\n{out}");

    // A second install refuses, unless it is told to overwrite.
    let (code, _, err) = run(
        "demo",
        &["shell", "install", "--shell", "bash", "--path", &shown],
    );
    assert_eq!(code, 5, "{err}");
    assert!(err.contains(&format!("{shown} already exists")), "{err}");
    assert!(err.contains("pass --force to overwrite it"), "{err}");

    let (code, _, err) = run(
        "demo",
        &[
            "shell", "install", "--shell", "bash", "--path", &shown, "--force",
        ],
    );
    assert_eq!(code, 0, "{err}");
    assert_eq!(
        std::fs::read_to_string(&target).expect("the script"),
        Kind::Bash.script("demo"),
        "--force writes the script again"
    );

    // And uninstall removes it, once.
    let (code, _, err) = run(
        "demo",
        &["shell", "uninstall", "--shell", "bash", "--path", &shown],
    );
    assert_eq!(code, 0, "{err}");
    assert!(!target.exists(), "the script is gone");
    let (code, _, err) = run(
        "demo",
        &["shell", "uninstall", "--shell", "bash", "--path", &shown],
    );
    assert_eq!(code, 4, "{err}");
    assert!(err.contains(&format!("{shown} does not exist")), "{err}");

    let _ = std::fs::remove_dir_all(&directory);
}

#[test]
fn completions_writes_every_script_and_the_readme() {
    let directory =
        std::env::temp_dir().join(format!("narthex-completions-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&directory);
    std::fs::create_dir_all(&directory).expect("a directory to write in");
    let shown = directory.display().to_string();

    let (code, out, err) = run("demo", &["--json", "shell", "completions", &shown]);
    assert_eq!(code, 0, "{err}");
    let record: Value = narthex::serde_json::from_str(out.trim()).expect("one record");
    assert_eq!(record["directory"], json!(shown));
    let written: Vec<String> = record["files"]
        .as_array()
        .expect("files")
        .iter()
        .map(|path| path.as_str().expect("a path").to_string())
        .collect();
    assert_eq!(written.len(), 5, "{written:?}");

    for kind in Kind::ALL {
        let path = directory.join(kind.filename("demo"));
        assert_eq!(
            std::fs::read_to_string(&path).expect("a script"),
            kind.script("demo"),
            "{} is the script the command prints",
            kind.name()
        );
    }
    let readme = std::fs::read_to_string(directory.join("README.md")).expect("a README");
    assert!(
        readme.starts_with("# Shell completion for demo\n\n"),
        "{readme}"
    );
    assert!(readme.ends_with(". <dir>/demo.ps1`\n"), "{readme}");

    let _ = std::fs::remove_dir_all(&directory);
}

#[test]
fn the_group_is_declared_where_the_reference_declares_it() {
    // The manifest is the app's declaration, and the two faces write the same
    // one: a service group that named a different module in Rust would be a
    // difference in the document, which `reference.rs` compares against the
    // Python app's own. TASK-94's fifth criterion is about the body, not the
    // declaration -- see `every_command_of_the_group_is_answered_here`.
    let app = App::builder("demo").build();
    let document = app.document().to_value().to_string();
    assert!(document.contains("narthex.shell.commands"), "{document}");
}

#[test]
fn every_command_of_the_group_is_answered_here() {
    // Nothing in the group falls through to "no body for ...", which is what a
    // declared-but-unserved command answers.
    let directory = std::env::temp_dir().join(format!("narthex-group-{}", std::process::id()));
    let shown = directory.display().to_string();
    let cases: Vec<Vec<&str>> = vec![
        vec!["shell", "completion", "bash"],
        vec!["shell", "completions", &shown],
        vec!["shell", "install", "--shell", "zsh", "--path", &shown],
        vec!["shell", "uninstall", "--shell", "zsh", "--path", &shown],
        vec!["shell", "uninstall", "--shell", "zsh", "--path", &shown],
    ];
    for argv in cases {
        let (_, _, err) = run("demo", &argv);
        assert!(
            !err.contains("no body for"),
            "{argv:?} is answered here: {err}"
        );
    }
    let _ = std::fs::remove_dir_all(&directory);
}

#[test]
fn a_name_the_reference_refuses_is_refused_the_same_way() {
    assert_eq!(
        Kind::parse("cmd").expect_err("cmd has none"),
        "cmd.exe has no programmable completion, so there is no script to write for it"
    );
    assert!(kind::readme("demo", &HashMap::new(), &PathBuf::from("/home/ada")).contains("demo"));
}
