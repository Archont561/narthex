//! The agent surface against the reference's own answers (task-96).
//!
//! `conformance/agents/` holds three files the reference produced from one
//! declaration: the IR document, the `tools/list` result and the skill
//! document. This test projects the last two from the first and compares them
//! byte for byte, so parity is measured rather than described.
//!
//! Regenerate the fixtures with `crossgrain run agents-fixtures`; the Python
//! side of the comparison is `tools/tests/test_agents_fixtures.py`.

#![allow(clippy::result_large_err)]

use std::path::PathBuf;

use narthex_core::agents::{self, Policy, exposed, targets, tool};
use narthex_core::ir;
use narthex_core::serde_json::{self, Value};

/// The fixtures, as the reference wrote them.
fn fixtures() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../conformance/agents")
}

/// The declared surface, read as the document both faces are given.
fn surface() -> ir::model::Node {
    let text =
        std::fs::read_to_string(fixtures().join("surface.json")).expect("the surface fixture");
    ir::read::read_document(&text)
        .expect("a readable document")
        .node
}

#[test]
fn the_tools_are_the_reference_tools() {
    let root = surface();
    let policy = Policy::new();
    let listed: Vec<Value> = targets(&root)
        .iter()
        .filter(|target| exposed(target, &policy))
        .map(tool::tool_definition)
        .collect();
    let expected =
        std::fs::read_to_string(fixtures().join("tools.json")).expect("the tools fixture");
    let actual = serde_json::to_string_pretty(&Value::Array(listed)).expect("a document") + "\n";
    assert_eq!(actual, expected);
}

#[test]
fn the_skill_document_is_the_reference_document() {
    let root = surface();
    let actual = agents::skill_document(&root, &Policy::new());
    let expected = std::fs::read_to_string(fixtures().join("skill.md")).expect("the skill fixture");
    assert_eq!(actual, expected);
}

#[test]
fn a_builtin_command_is_never_exposed() {
    let root = surface();
    let policy = Policy::new();
    let names: Vec<String> = targets(&root)
        .iter()
        .filter(|target| exposed(target, &policy))
        .map(agents::Target::tool_name)
        .collect();
    assert!(
        !names.iter().any(|name| name.starts_with("demo_agents")),
        "{names:?}"
    );
    assert!(
        !names.iter().any(|name| name.starts_with("demo_config")),
        "{names:?}"
    );
    assert!(
        !names.iter().any(|name| name.starts_with("demo_shell")),
        "{names:?}"
    );
}

#[test]
fn the_nearest_group_wins_and_a_command_opts_back_in() {
    let root = surface();
    let policy = Policy::new();
    let names: Vec<String> = targets(&root)
        .iter()
        .filter(|target| exposed(target, &policy))
        .map(agents::Target::tool_name)
        .collect();
    assert!(
        names.contains(&"demo_report_forced".to_string()),
        "{names:?}"
    );
    assert!(
        !names.contains(&"demo_report_summary".to_string()),
        "{names:?}"
    );
    assert!(!names.contains(&"demo_admin_wipe".to_string()), "{names:?}");
}

#[test]
fn the_apps_own_list_narrows_exposure_by_the_first_word() {
    let root = surface();
    let policy = Policy::new().expose(["greet", "report"]);
    let names: Vec<String> = targets(&root)
        .iter()
        .filter(|target| exposed(target, &policy))
        .map(agents::Target::tool_name)
        .collect();
    assert_eq!(names, ["demo_greet", "demo_report_forced"]);
}

#[test]
fn a_required_secret_input_stops_the_surface_from_being_declared() {
    let mut root = surface();
    let token = param(&mut root, &["deploy"], "token");
    token.required = true;
    let problems = agents::problems(&root, &Policy::new());
    assert_eq!(
        problems,
        [concat!(
            "agents mcp: demo deploy needs the secret input 'token' and cannot be exposed; ",
            "add mcp=False to the command or give the input a default",
        )]
    );
}

#[test]
fn two_commands_that_would_be_one_tool_are_refused() {
    let mut root = surface();
    // `report forced` and a root command called `report_forced` join their path
    // with underscores to the same tool name -- the reference's own example.
    let twin = mount(&mut root, &["report", "forced"]).clone();
    let mut twin = twin;
    twin.name = "report_forced".to_string();
    root.full
        .as_mut()
        .expect("a readable app")
        .commands
        .push(twin);
    let problems = agents::problems(&root, &Policy::new());
    assert_eq!(
        problems,
        ["agents mcp: two tools would be named 'demo_report_forced'"]
    );
}

/// The descriptor of one command in the document: the words after the app's
/// own name reach it.
fn mount<'a>(root: &'a mut ir::model::Node, words: &[&str]) -> &'a mut ir::model::Mount {
    let (command, groups) = words.split_last().expect("a command word");
    let mut node: &mut ir::model::Node = root;
    for group in groups {
        let full = node.full.as_mut().expect("a readable app");
        node = full
            .apps
            .iter_mut()
            .find(|child| child.name == *group)
            .expect("the group is declared");
    }
    let full = node.full.as_mut().expect("a readable group");
    full.commands
        .iter_mut()
        .find(|mount| mount.name == *command)
        .expect("the command is declared")
}

/// One input of one command, by name.
fn param<'a>(
    root: &'a mut ir::model::Node,
    words: &[&str],
    name: &str,
) -> &'a mut ir::model::Input {
    mount(root, words)
        .command
        .params
        .iter_mut()
        .find(|param| param.name == name)
        .expect("the input is declared")
}
