//! `<app> config` answers from the app's own settings (task-95).
//!
//! The five commands the reference declares -- `path`, `list`, `get`, `set` and
//! `init` -- are driven here through the pipeline, so what is compared is what a
//! person sees: the record a command writes, the status it exits with, and the
//! file it leaves behind. The layers are the reference's order, defaults then
//! the global file, the local file, the environment and `--set`, and every
//! refusal is the reference's own wording.

#![cfg(feature = "cli")]
#![allow(clippy::result_large_err)]

use std::collections::HashMap;
use std::fs;
use std::path::{Path, PathBuf};

use narthex::failures::Failure;
use narthex::host::BufferSink;
use narthex::serde_json::{Value, json};
use narthex::settings::{Setting, Settings};
use narthex::{App, Command, Line, Native, Param, run_with};

/// A directory of this test's own, removed when it goes.
struct Scratch {
    path: PathBuf,
}

impl Scratch {
    fn new(name: &str) -> Scratch {
        let path =
            std::env::temp_dir().join(format!("narthex-config-{}-{name}", std::process::id()));
        let _ = fs::remove_dir_all(&path);
        fs::create_dir_all(&path).expect("a scratch directory");
        Scratch { path }
    }

    /// A project root inside the scratch directory: a `.git` says it is one.
    fn rooted(&self) -> PathBuf {
        let root = self.path.join("project");
        fs::create_dir_all(root.join(".git")).expect("a project root");
        root
    }

    fn write(&self, name: &str, text: &str) -> PathBuf {
        let path = self.path.join(name);
        if let Some(parent) = path.parent() {
            fs::create_dir_all(parent).expect("a directory");
        }
        fs::write(&path, text).expect("a file");
        path
    }
}

impl Drop for Scratch {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.path);
    }
}

/// The model every case reads: a flag, a number, a secret and a list.
fn model(global: &Path) -> Settings {
    Settings::new("Prefs")
        .format("toml")
        .global_path(global)
        .setting(
            Setting::new("debug", "bool")
                .default(false)
                .help("Verbose logging"),
        )
        .setting(Setting::new("workers", "int").default(4))
        .setting(Setting::new("token", "str").default("").secret())
}

/// One app with the model and one ordinary command, so the root is an app.
fn app(global: &Path) -> App {
    App::builder("demo")
        .command(Command::new("greet").summary("Say hello.").handler(
            module_path!(),
            "greet",
            |_args| async { Ok::<Value, Failure>(json!("hello")) },
        ))
        .settings(model(global))
        .build()
}

/// What one run answered: its status, its records, and stderr.
fn run(app: &App, dir: &Path, argv: &[&str], env: &HashMap<String, String>) -> (i32, Vec<Value>) {
    let out = BufferSink::new();
    let err = BufferSink::new();
    let host = Native::new(app, &out, &err).cwd(dir).environ(env);
    let words: Vec<String> = argv.iter().map(|word| word.to_string()).collect();
    let report = run_with(&host, &Line { argv: &words, env });
    (report.exit_code, report.records)
}

/// The failure one run answered with, for the refusals a test compares word for
/// word.
fn failure(app: &App, dir: &Path, argv: &[&str], env: &HashMap<String, String>) -> Failure {
    let out = BufferSink::new();
    let err = BufferSink::new();
    let host = Native::new(app, &out, &err).cwd(dir).environ(env);
    let words: Vec<String> = argv.iter().map(|word| word.to_string()).collect();
    let report = run_with(&host, &Line { argv: &words, env });
    report.failure.expect("a failure")
}

fn empty() -> HashMap<String, String> {
    HashMap::new()
}

#[test]
fn the_app_carries_its_settings_and_mounts_the_group() {
    let scratch = Scratch::new("document");
    let global = scratch.path.join("global.toml");
    let app = app(&global);
    let document = app.document().to_value();
    let settings = document.get("settings").expect("the settings body");
    assert_eq!(settings["name"], json!("Prefs"));
    assert_eq!(settings["format"], json!("toml"));
    let fields = settings["fields"].as_array().expect("fields");
    assert_eq!(fields.len(), 3);
    assert_eq!(fields[2]["secret"], json!(true));
    let apps = document["apps"].as_array().expect("apps");
    let names: Vec<&str> = apps
        .iter()
        .map(|node| node["name"].as_str().unwrap_or_default())
        .collect();
    // The group mounts before `shell`, which is the order the reference writes.
    assert_eq!(names, ["config", "shell"]);
    let config = &apps[0];
    assert_eq!(config["mcp"], json!(false));
    assert_eq!(config["help"], json!("Read and write the settings files."));
    let commands: Vec<&str> = config["commands"]
        .as_array()
        .expect("commands")
        .iter()
        .map(|mount| mount["name"].as_str().unwrap_or_default())
        .collect();
    assert_eq!(commands, ["path", "list", "get", "set", "init"]);
    assert_eq!(
        config["commands"][0]["command"]["qualname"],
        json!("config_group.<locals>.show_path")
    );
    assert_eq!(
        config["commands"][3]["command"]["module"],
        json!("narthex.settings.commands")
    );
}

#[test]
fn path_answers_the_format_and_the_file_it_would_write() {
    let scratch = Scratch::new("path");
    let root = scratch.rooted();
    let global = scratch.path.join("global.toml");
    let app = app(&global);
    let (code, records) = run(&app, &root, &["config", "path"], &empty());
    assert_eq!(code, 0);
    assert_eq!(
        records,
        [json!({
            "format": "toml",
            "global": global.display().to_string(),
            "local": null,
        })]
    );
}

#[test]
fn path_finds_the_local_file_walking_up_to_the_project_root() {
    let scratch = Scratch::new("path-local");
    let root = scratch.rooted();
    let deep = root.join("app/src");
    fs::create_dir_all(&deep).expect("a working directory");
    let file = scratch.write("project/demo.toml", "workers = 8\n");
    let app = app(&scratch.path.join("global.toml"));
    let (code, records) = run(&app, &deep, &["config", "path"], &empty());
    assert_eq!(code, 0);
    assert_eq!(
        records[0]["local"],
        json!(
            fs::canonicalize(&file)
                .expect("a path")
                .display()
                .to_string()
        )
    );
}

#[test]
fn list_reports_every_setting_with_its_source_and_masks_a_secret() {
    let scratch = Scratch::new("list");
    let root = scratch.rooted();
    scratch.write("project/demo.toml", "workers = 8\ntoken = \"hunter2\"\n");
    let app = app(&scratch.path.join("global.toml"));
    let (code, records) = run(&app, &root, &["config", "list"], &empty());
    assert_eq!(code, 0);
    let rows = records.last().expect("a record");
    let rows = rows.as_array().expect("one row per setting");
    assert_eq!(rows.len(), 3);
    assert_eq!(
        rows[0],
        json!({"key": "debug", "value": false, "source": "default"})
    );
    assert_eq!(
        rows[1],
        json!({"key": "workers", "value": 8, "source": "local"})
    );
    assert_eq!(
        rows[2],
        json!({"key": "token", "value": "********", "source": "local"})
    );
}

#[test]
fn list_reveals_a_secret_only_when_it_is_asked() {
    let scratch = Scratch::new("reveal");
    let root = scratch.rooted();
    scratch.write("project/demo.toml", "token = \"hunter2\"\n");
    let app = app(&scratch.path.join("global.toml"));
    let (_, records) = run(&app, &root, &["config", "list", "--reveal"], &empty());
    let rows = records.last().expect("a record");
    assert_eq!(rows[2]["value"], json!("hunter2"));
    let (_, records) = run(&app, &root, &["config", "get", "token"], &empty());
    assert_eq!(records, [json!("********")]);
    let (_, records) = run(
        &app,
        &root,
        &["config", "get", "token", "--reveal"],
        &empty(),
    );
    assert_eq!(records, [json!("hunter2")]);
}

#[test]
fn set_writes_the_file_in_the_models_order() {
    let scratch = Scratch::new("set");
    let root = scratch.rooted();
    let app = app(&scratch.path.join("global.toml"));
    let (code, records) = run(&app, &root, &["config", "set", "workers=8"], &empty());
    assert_eq!(code, 0);
    let file = fs::canonicalize(root.join("demo.toml")).expect("the file it wrote");
    assert_eq!(
        records,
        [json!({"key": "workers", "value": 8, "file": file.display().to_string()})]
    );
    assert_eq!(fs::read_to_string(&file).expect("a file"), "workers = 8\n");
    // A second assignment keeps the first, in the model's order.
    let (code, _) = run(&app, &root, &["config", "set", "token=abc"], &empty());
    assert_eq!(code, 0);
    assert_eq!(
        fs::read_to_string(&file).expect("a file"),
        "workers = 8\ntoken = \"abc\"\n"
    );
}

#[test]
fn set_writes_nothing_under_a_dry_run() {
    let scratch = Scratch::new("dry-run");
    let root = scratch.rooted();
    let app = app(&scratch.path.join("global.toml"));
    let (code, _) = run(
        &app,
        &root,
        &["--dry-run", "config", "set", "workers=8"],
        &empty(),
    );
    assert_eq!(code, 0);
    assert!(!root.join("demo.toml").exists(), "a dry run writes no file");
}

#[test]
fn set_refuses_an_assignment_that_is_not_key_value() {
    let scratch = Scratch::new("set-shape");
    let root = scratch.rooted();
    let app = app(&scratch.path.join("global.toml"));
    let refused = failure(&app, &root, &["config", "set", "workers"], &empty());
    assert_eq!(refused.message, "expected KEY=VALUE, not 'workers'");
    assert_eq!(refused.exit_code, 2);
}

#[test]
fn init_writes_the_values_and_leaves_a_secret_empty() {
    let scratch = Scratch::new("init");
    let root = scratch.rooted();
    let mut env = HashMap::new();
    env.insert("DEMO_TOKEN".to_string(), "hunter2".to_string());
    let app = app(&scratch.path.join("global.toml"));
    let (code, records) = run(&app, &root, &["config", "init"], &env);
    assert_eq!(code, 0);
    let file = fs::canonicalize(root.join("demo.toml")).expect("the file it wrote");
    assert_eq!(
        records,
        [json!({"file": file.display().to_string(), "settings": 3})]
    );
    assert_eq!(
        fs::read_to_string(&file).expect("a file"),
        "debug = false\nworkers = 4\ntoken = \"\"\n"
    );
}

#[test]
fn init_refuses_an_existing_file_and_force_overwrites_it() {
    let scratch = Scratch::new("init-force");
    let root = scratch.rooted();
    scratch.write("project/demo.toml", "workers = 99\n");
    let app = app(&scratch.path.join("global.toml"));
    let refused = failure(&app, &root, &["config", "init"], &empty());
    assert_eq!(
        refused.message,
        format!(
            "{} already exists",
            fs::canonicalize(root.join("demo.toml")).unwrap().display()
        )
    );
    assert_eq!(
        refused.hint.as_deref(),
        Some("pass --force to overwrite it")
    );
    assert_eq!(refused.exit_code, 5);
    let (code, _) = run(&app, &root, &["config", "init", "--force"], &empty());
    assert_eq!(code, 0);
    // The file it overwrites is a layer of the model, so the value written back
    // is the one it already held -- the reference merges before it writes.
    assert_eq!(
        fs::read_to_string(root.join("demo.toml")).expect("a file"),
        "debug = false\nworkers = 99\ntoken = \"\"\n"
    );
}

#[test]
fn the_layers_are_read_in_the_order_the_reference_states() {
    let scratch = Scratch::new("layers");
    let root = scratch.rooted();
    let global = scratch.write("global.toml", "workers = 2\ndebug = true\n");
    scratch.write("project/demo.toml", "workers = 8\n");
    let mut env = HashMap::new();
    env.insert("DEMO_TOKEN".to_string(), "from-env".to_string());
    let app = app(&global);
    let (code, records) = run(&app, &root, &["config", "list"], &env);
    assert_eq!(code, 0);
    let rows = records.last().expect("a record").clone();
    assert_eq!(
        rows[0],
        json!({"key": "debug", "value": true, "source": "global"})
    );
    assert_eq!(
        rows[1],
        json!({"key": "workers", "value": 8, "source": "local"})
    );
    assert_eq!(
        rows[2],
        json!({"key": "token", "value": "********", "source": "env"})
    );
    // `--set` is the last layer of all.
    let (_, records) = run(
        &app,
        &root,
        &["--set", "workers=16", "config", "list"],
        &env,
    );
    let rows = records.last().expect("a record").clone();
    assert_eq!(
        rows[1],
        json!({"key": "workers", "value": 16, "source": "override"})
    );
}

#[test]
fn a_value_of_the_wrong_kind_is_refused_with_the_reference_message() {
    let scratch = Scratch::new("wrong-kind");
    let root = scratch.rooted();
    scratch.write("project/demo.toml", "workers = \"many\"\n");
    let app = app(&scratch.path.join("global.toml"));
    let refused = failure(&app, &root, &["config", "list"], &empty());
    assert_eq!(
        refused.message,
        format!(
            "{}: setting 'workers' must be int, not str",
            fs::canonicalize(root.join("demo.toml")).unwrap().display()
        )
    );
    assert_eq!(refused.exit_code, 1);
}

#[test]
fn an_unknown_setting_on_the_command_line_is_a_usage_error() {
    let scratch = Scratch::new("unknown-set");
    let root = scratch.rooted();
    let app = app(&scratch.path.join("global.toml"));
    let refused = failure(
        &app,
        &root,
        &["--set", "nope=1", "config", "get", "workers"],
        &empty(),
    );
    assert_eq!(refused.message, "--set: unknown setting 'nope'");
    assert_eq!(
        refused.hint.as_deref(),
        Some("known settings: debug, workers, token")
    );
    assert_eq!(refused.exit_code, 2);
}

#[test]
fn an_unknown_setting_name_is_a_usage_error_naming_the_known_ones() {
    let scratch = Scratch::new("unknown-get");
    let root = scratch.rooted();
    let app = app(&scratch.path.join("global.toml"));
    let refused = failure(&app, &root, &["config", "get", "nope"], &empty());
    assert_eq!(refused.message, "unknown setting 'nope'");
    assert_eq!(refused.exit_code, 2);
}

#[test]
fn the_global_scope_needs_a_global_file() {
    let scratch = Scratch::new("global");
    let root = scratch.rooted();
    let app = App::builder("demo")
        .command(Command::new("greet").param(Param::argument("who")).handler(
            module_path!(),
            "greet",
            |_args| async { Ok::<Value, Failure>(json!("hello")) },
        ))
        .settings(Settings::new("Prefs").setting(Setting::new("debug", "bool").default(false)))
        .build();
    let refused = failure(
        &app,
        &root,
        &["config", "set", "debug=true", "--scope", "global"],
        &empty(),
    );
    assert_eq!(refused.message, "this app has no global config file");
    assert_eq!(refused.hint.as_deref(), Some("pass --scope local"));
    assert_eq!(refused.exit_code, 2);
}
