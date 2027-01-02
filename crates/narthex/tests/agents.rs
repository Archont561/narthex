//! The agent surface a Rust app declares is the reference's (task-96).
//!
//! `tools/src/narthex_repo/agents_fixtures.py` declares one app -- four
//! commands, two groups, an opt-in inside a closed group, a secret, an enum and
//! a settings model -- and the reference writes three files from it: the
//! declaration itself (`surface.json`), `tools/list` (`tools.json`) and the
//! skill document (`skill.md`). The same app is declared here with the builder,
//! and what is compared is what those three files say: the group's IR, the
//! tools in the order the tree declares them, and the document byte for byte.
//!
//! The paths are the ones the reference reads, so a Rust group that drifts from
//! `narthex.agents.commands` fails here rather than at a client's `tools/list`.

#![cfg(feature = "cli")]

use std::collections::HashMap;

use narthex::agents::Agent;
use narthex::failures::Failure;
use narthex::host::BufferSink;
use narthex::serde_json::{Value, json};
use narthex::settings::{Setting, Settings};
use narthex::{App, Command, Line, Native, Param, run_with};

/// The module the reference files the fixture's bodies under: what the
/// document's `module` says on both faces.
const MODULE: &str = "narthex_repo.agents_fixtures";

/// The committed fixture of that name, as the reference wrote it last.
fn fixture(name: &str) -> String {
    let path = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../conformance/agents")
        .join(name);
    std::fs::read_to_string(&path).unwrap_or_else(|error| panic!("{}: {error}", path.display()))
}

/// The fixture's JSON, parsed.
fn fixture_json(name: &str) -> Value {
    narthex::serde_json::from_str(&fixture(name)).unwrap_or_else(|error| panic!("{name}: {error}"))
}

/// The keys that say where a declaration is written rather than what it says.
const LOCATIONS: [&str; 3] = ["file", "line", "source"];

/// A value with its provenance removed, the way the fixture writer removes it.
fn without_provenance(value: &Value) -> Value {
    match value {
        Value::Object(fields) => Value::Object(
            fields
                .iter()
                .filter(|(key, _)| !LOCATIONS.contains(&key.as_str()))
                .map(|(key, item)| (key.clone(), without_provenance(item)))
                .collect(),
        ),
        Value::Array(items) => Value::Array(items.iter().map(without_provenance).collect()),
        other => other.clone(),
    }
}

/// The fixture app, declared the way `agents_fixtures.py` declares it.
fn app() -> App {
    App::builder("demo")
        .help("A demo app.")
        .agent(Agent::new())
        .settings(
            Settings::new("Prefs")
                .setting(
                    Setting::new("token", "str")
                        .default("")
                        .secret()
                        .help("API token"),
                )
                .setting(
                    Setting::new("region", "str")
                        .default("eu")
                        .help("Where the work runs"),
                )
                .setting(Setting::new("verbose", "bool").default(false)),
        )
        .command(
            Command::new("greet")
                .summary("Say hello.")
                .description("A longer description.")
                .returns("str", &[])
                .param(Param::argument("name").r#type("str").required(true))
                .param(
                    Param::field("times")
                        .r#type("int")
                        .required(false)
                        .default(1)
                        .help("How often"),
                )
                .handler(MODULE, "greet", |_args| async {
                    Ok::<Value, Failure>(json!("Hello"))
                }),
        )
        .command(
            Command::new("bare")
                .returns("str", &[])
                .handler(MODULE, "bare", |_args| async {
                    Ok::<Value, Failure>(json!("bare"))
                }),
        )
        .command(
            Command::new("deploy")
                .summary("Deploy it.")
                .returns("str", &[])
                .param(
                    Param::field("target")
                        .r#type("Literal['dev', 'prod']")
                        .required(true)
                        .choices(["dev", "prod"])
                        .help("Where to deploy"),
                )
                .param(
                    Param::field("token")
                        .r#type("str")
                        .required(false)
                        .default("")
                        .secret()
                        .help("The token"),
                )
                .handler(MODULE, "deploy", |_args| async {
                    Ok::<Value, Failure>(json!("deployed"))
                }),
        )
        .command(
            Command::new("count")
                .summary("Count things.")
                .returns("int", &[])
                .param(Param::argument("n").r#type("int").required(true))
                .param(
                    Param::field("tags")
                        .r#type("list[str]")
                        .required(false)
                        .help("Tags to attach"),
                )
                .handler(MODULE, "count", |_args| async {
                    Ok::<Value, Failure>(json!(0))
                }),
        )
        .include(
            App::group("report")
                .mcp(false)
                .command(
                    Command::new("summary")
                        .summary("Summarise the report.")
                        .returns("str", &[])
                        .handler(MODULE, "summary", |_args| async {
                            Ok::<Value, Failure>(json!("summary"))
                        }),
                )
                .command(
                    Command::new("forced")
                        .summary("Force the report.")
                        .returns("str", &[])
                        .mcp(true)
                        .handler(MODULE, "forced", |_args| async {
                            Ok::<Value, Failure>(json!("forced"))
                        }),
                ),
        )
        .include(
            App::group("admin").mcp(false).command(
                Command::new("wipe")
                    .summary("Delete everything.")
                    .returns("str", &[])
                    .handler(MODULE, "wipe", |_args| async {
                        Ok::<Value, Failure>(json!("deleted"))
                    }),
            ),
        )
        .build()
}

/// One run of an argv against the app: its status and its records.
fn run(app: &App, argv: &[&str]) -> (i32, Vec<Value>) {
    let out = BufferSink::new();
    let err = BufferSink::new();
    let env = HashMap::new();
    let host = Native::new(app, &out, &err).environ(&env);
    let words: Vec<String> = argv.iter().map(|word| word.to_string()).collect();
    let report = run_with(
        &host,
        &Line {
            argv: &words,
            env: &env,
        },
    );
    (report.exit_code, report.records)
}

/// One named child node of the document's tree, as IR.
fn child(document: &Value, name: &str) -> Value {
    document["apps"]
        .as_array()
        .expect("the app's children")
        .iter()
        .find(|node| node["name"] == json!(name))
        .unwrap_or_else(|| panic!("no `{name}` group in the document"))
        .clone()
}

#[test]
fn the_group_is_the_reference_group() {
    let declared = app();
    let document = declared.document().to_value();
    let group = without_provenance(&child(&document, "agents"));
    let reference = without_provenance(&child(&fixture_json("surface.json"), "agents"));
    assert_eq!(group, reference);
}

#[test]
fn the_groups_are_mounted_in_the_reference_order() {
    let declared = app();
    let document = declared.document().to_value();
    let names: Vec<&str> = document["apps"]
        .as_array()
        .expect("the app's children")
        .iter()
        .map(|node| node["name"].as_str().expect("a node's name"))
        .collect();
    assert_eq!(names, ["report", "admin", "config", "agents", "shell"]);
}

#[test]
fn the_tool_definition_is_the_reference_tool() {
    let declared = app();
    let node = &declared.document().node;
    let policy = declared
        .agent()
        .expect("the fixture declares an agent")
        .policy();
    let tools: Vec<Value> = narthex_core::agents::exposure::exposed_targets(node, policy)
        .iter()
        .map(narthex_core::agents::tool_definition)
        .collect();
    assert_eq!(Value::Array(tools), fixture_json("tools.json"));
}

#[test]
fn the_skill_document_is_the_reference_bytes() {
    let declared = app();
    let (status, records) = run(&declared, &["agents", "skill"]);
    assert_eq!(status, 0);
    assert_eq!(records.len(), 1);
    assert_eq!(
        records[0].as_str().expect("the document is a string"),
        fixture("skill.md")
    );
}

#[test]
fn the_group_is_not_exposed_to_agents() {
    let declared = app();
    let node = &declared.document().node;
    let policy = declared
        .agent()
        .expect("the fixture declares an agent")
        .policy();
    let names: Vec<String> = narthex_core::agents::exposure::exposed_targets(node, policy)
        .iter()
        .map(narthex_core::agents::tool_name)
        .collect();
    assert_eq!(
        names,
        [
            "demo_greet",
            "demo_bare",
            "demo_deploy",
            "demo_count",
            "demo_report_forced"
        ]
    );
}

#[test]
fn mcp_refuses_until_the_server_lands() {
    let declared = app();
    let (status, _) = run(&declared, &["agents", "mcp"]);
    assert_ne!(status, 0);
}
