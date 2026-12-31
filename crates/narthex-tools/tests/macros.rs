//! Integration tests for the macro-based `ToolsApp` composition root.
//!
//! The installed application, rather than a test-only dogfood app, is the
//! authoring surface exercised here.

#![allow(clippy::result_large_err)]

use cargo_narthex::app::ToolsApp;
use narthex::Application;
use narthex::serde_json::{Value, json};

#[test]
fn tools_app_declares_the_same_fifteen_public_commands() {
    let app = <ToolsApp as Application>::app();
    let full = app.document().node.full.as_ref().expect("the app builds");
    let names: Vec<&str> = full
        .commands
        .iter()
        .map(|command| command.name.as_str())
        .collect();
    assert_eq!(
        names,
        [
            "version", "add", "check", "clients", "commands", "deps", "docs", "doctor", "explain",
            "ir", "manifest", "new", "routes", "run", "test",
        ]
    );

    let version = full
        .commands
        .iter()
        .find(|command| command.name == "version")
        .expect("version is declared");
    assert_eq!(
        version.command.module.as_deref(),
        Some("cargo_narthex::app")
    );
    let add = full
        .commands
        .iter()
        .find(|command| command.name == "add")
        .expect("add is declared");
    assert_eq!(
        add.command.module.as_deref(),
        Some("cargo_narthex::commands")
    );
}

#[test]
fn tools_app_runs_its_macro_declared_version_command() {
    narthex::assert_run!(
        <ToolsApp as Application>::app(),
        ["version"],
        0,
        vec![json!(env!("CARGO_PKG_VERSION"))],
        format!("{}\n", env!("CARGO_PKG_VERSION")),
        ""
    );
}

#[test]
fn planned_commands_keep_their_plan_slot_out_of_the_cli() {
    let app = <ToolsApp as Application>::app();
    let full = app.document().node.full.as_ref().expect("the app builds");
    for name in ["add", "new"] {
        let command = full
            .commands
            .iter()
            .find(|command| command.name == name)
            .unwrap_or_else(|| panic!("{name} is declared"));
        assert!(
            command
                .command
                .params
                .iter()
                .all(|param| param.name != "plan"),
            "{name} must not expose Plan as a CLI input"
        );
    }
}

#[test]
fn the_document_remains_serializable() {
    let value: Value = <ToolsApp as Application>::app().document().to_value();
    assert_eq!(value["name"], json!("narthex"));
}
