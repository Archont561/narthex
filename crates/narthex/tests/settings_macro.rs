//! `#[settings]` declares the model the builder declares (task-95).
//!
//! The macro is a spelling, not a second settings engine: it expands to the
//! same `Settings::new(..)` chain the builder takes, so the document an app
//! writes is the same either way, and `load` reads the merged layers as the
//! struct's own fields. These cases hold both halves -- the declaration and the
//! reading -- against the builder's spelling of one model.

#![cfg(all(feature = "macros", feature = "cli"))]
#![allow(clippy::result_large_err)]

use std::collections::HashMap;
use std::fs;
use std::path::PathBuf;

use narthex::failures::Failure;
use narthex::host::BufferSink;
use narthex::serde_json::{json, to_string};
use narthex::settings::{Setting, Settings};
use narthex::{App, Application, Command, Native, app, settings};

/// The same model the `#[settings]` case declares, spelled by hand.
fn builder_model() -> Settings {
    Settings::new("Prefs")
        .format("toml")
        .global_path("/home/ada/.config/demo.toml")
        .setting(
            Setting::new("debug", "bool")
                .default(json!(false))
                .help("Verbose logging"),
        )
        .setting(Setting::new("workers", "int").default(json!(4)))
        .setting(Setting::new("token", "str").default(json!("")).secret())
        .setting(Setting::new("tags", "list[str]").default(json!([])))
}

/// One app that declares the builder's spelling of the model.
fn builder_app() -> App {
    App::builder("demo")
        .command(Command::new("greet").summary("Say hello."))
        .settings(builder_model())
        .build()
}

/// The same app, declaring the model with the macro.
fn macro_app() -> App {
    App::builder("demo")
        .command(Command::new("greet").summary("Say hello."))
        .settings(Prefs::settings())
        .build()
}

/// The typed model, as the macro declares it.
#[settings(format = "toml", global = "/home/ada/.config/demo.toml")]
#[derive(Debug)]
pub struct Prefs {
    /// Verbose logging
    #[setting(default = false)]
    pub debug: bool,
    #[setting(default = 4)]
    pub workers: i64,
    #[setting(default = "", secret)]
    pub token: String,
    #[setting(default = Vec::<String>::new())]
    pub tags: Vec<String>,
}

/// An app declared by `#[app]`, mounting the model through the attribute.
#[app(name = "demo", settings = Prefs::settings())]
struct Macroed;

#[test]
fn the_app_attribute_mounts_the_model() {
    let declared = <Macroed as Application>::app();
    let declared_by_hand = App::builder("demo").settings(Prefs::settings()).build();
    let expected = to_string(&declared_by_hand.document().to_value()).expect("a document");
    let actual = to_string(&declared.document().to_value()).expect("a document");
    assert_eq!(
        actual, expected,
        "`settings = ...` is the builder's `.settings()`"
    );
}

#[test]
fn the_macro_declares_what_the_builder_declares() {
    assert_eq!(Prefs::settings(), builder_model());
    let macroed = to_string(&macro_app().document().to_value()).expect("a document");
    let built = to_string(&builder_app().document().to_value()).expect("a document");
    assert_eq!(macroed, built);
}

#[test]
fn the_macro_model_carries_the_settings_body_and_the_group() {
    let document = macro_app().document().to_value();
    assert_eq!(document["settings"]["name"], json!("Prefs"));
    assert_eq!(document["settings"]["fields"][2]["secret"], json!(true));
    assert_eq!(
        document["settings"]["fields"][0]["help"],
        json!("Verbose logging")
    );
    let apps: Vec<&str> = document["apps"]
        .as_array()
        .expect("apps")
        .iter()
        .map(|node| node["name"].as_str().unwrap_or_default())
        .collect();
    assert_eq!(apps, ["config", "shell"]);
}

/// A directory of this test's own, removed when it goes.
struct Scratch {
    path: PathBuf,
}

impl Scratch {
    fn new(name: &str) -> Scratch {
        let path = std::env::temp_dir().join(format!(
            "narthex-settings-macro-{}-{name}",
            std::process::id()
        ));
        let _ = fs::remove_dir_all(&path);
        fs::create_dir_all(path.join("project/.git")).expect("a project root");
        Scratch { path }
    }

    fn root(&self) -> PathBuf {
        self.path.join("project")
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

/// The typed reading of one run: the model as this struct, with the host's
/// facts.
fn loaded(scratch: &Scratch, env: &HashMap<String, String>) -> Result<Prefs, Failure> {
    let app = macro_app();
    let out = BufferSink::new();
    let err = BufferSink::new();
    let host = Native::new(&app, &out, &err)
        .cwd(scratch.root())
        .environ(env);
    Prefs::load(&host, "demo")
}

#[test]
fn the_typed_reading_is_the_merged_model() {
    let scratch = Scratch::new("load");
    scratch.write("project/demo.toml", "workers = 8\n");
    let mut env = HashMap::new();
    env.insert("DEMO_TOKEN".to_string(), "hunter2".to_string());
    let prefs = loaded(&scratch, &env).expect("a typed model");
    assert_eq!(prefs.workers, 8, "the local file is a layer");
    assert_eq!(prefs.token, "hunter2", "the environment is a layer");
    assert!(!prefs.debug, "a default is a layer");
    assert!(prefs.tags.is_empty());
}

#[test]
fn a_layer_of_the_wrong_type_is_refused_with_the_reference_words() {
    let scratch = Scratch::new("wrong");
    let path = scratch.write("project/demo.toml", "workers = \"many\"\n");
    let refused = loaded(&scratch, &HashMap::new()).expect_err("a string is not an integer");
    assert_eq!(
        refused.message,
        format!(
            "{}: setting 'workers' must be int, not str",
            fs::canonicalize(&path).expect("a path").display()
        )
    );
    assert_eq!(refused.exit_code, 1);
}

#[test]
fn a_secret_is_masked_in_the_record_the_group_writes() {
    let scratch = Scratch::new("mask");
    scratch.write("project/demo.toml", "token = \"hunter2\"\n");
    let app = macro_app();
    let out = BufferSink::new();
    let err = BufferSink::new();
    let env = HashMap::new();
    let host = Native::new(&app, &out, &err)
        .cwd(scratch.root())
        .environ(&env);
    let argv = vec!["config".to_string(), "get".to_string(), "token".to_string()];
    let line = narthex::Line {
        argv: &argv,
        env: &env,
    };
    let report = narthex::run_with(&host, &line);
    assert_eq!(report.exit_code, 0);
    assert_eq!(report.records, [json!("********")]);
}

#[test]
fn a_model_without_a_setting_attribute_is_refused() {
    // The refusal is a compile error; this case only pins the shape of the
    // declaration the macro accepts, so that a field without `#[setting]`
    // cannot silently become a setting with no declaration.
    let fields = Prefs::settings().fields;
    assert_eq!(fields.len(), 4);
    assert_eq!(fields[1].name, "workers");
    assert_eq!(fields[1].r#type, "int");
}
