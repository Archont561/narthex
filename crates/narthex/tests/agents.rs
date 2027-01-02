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
use narthex::host::{BufferSink, ScriptSource};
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
                .handler(MODULE, "greet", |args| async move {
                    let name = args["name"].as_str().unwrap_or_default().to_string();
                    let times = args.get("times").and_then(Value::as_i64).unwrap_or(1);
                    let one = format!("Hello {name}");
                    let said = (0..times).map(|_| one.clone()).collect::<Vec<_>>();
                    Ok::<Value, Failure>(json!(said.join(" ")))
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
                .handler(MODULE, "deploy", |args| async move {
                    let target = args["target"].as_str().unwrap_or_default().to_string();
                    Ok::<Value, Failure>(json!(format!("deployed to {target}")))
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
                .handler(MODULE, "count", |args| async move {
                    Ok::<Value, Failure>(args["n"].clone())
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

/// The requests the fixture client pipelines, as lines of the protocol: the
/// same order, the same bodies, as `agents_fixtures.py` declares them.
fn requests() -> Vec<String> {
    [
        json!({
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "fixtures", "version": "1"},
            },
        }),
        json!({"jsonrpc": "2.0", "method": "notifications/initialized"}),
        json!({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
        json!({
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "demo_greet",
                "arguments": {"name": "Ada"},
                "_meta": {"progressToken": "p1"},
            },
        }),
        json!({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "demo_bare", "arguments": {}}}),
        json!({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "demo_nope", "arguments": {}}}),
        json!({
            "jsonrpc": "2.0",
            "id": 6,
            "method": "tools/call",
            "params": {"name": "demo_greet", "arguments": {"name": "Ada", "nope": 1}},
        }),
        json!({
            "jsonrpc": "2.0",
            "id": 7,
            "method": "tools/call",
            "params": {"name": "demo_deploy", "arguments": {"target": "dev"}},
        }),
        json!({"jsonrpc": "2.0", "id": 8, "method": "tools/call", "params": {"name": "demo_count", "arguments": {"n": 2}}}),
    ]
    .iter()
    .map(|request| request.to_string())
    .collect()
}

#[test]
fn the_protocol_answers_are_the_reference_answers() {
    let declared = app();
    let out = BufferSink::new();
    let err = BufferSink::new();
    let env = HashMap::new();
    let source = ScriptSource::new(requests());
    let host = Native::new(&declared, &out, &err)
        .environ(&env)
        .input(&source);
    let words = ["agents".to_string(), "mcp".to_string()];
    let report = run_with(
        &host,
        &Line {
            argv: &words,
            env: &env,
        },
    );
    assert_eq!(report.exit_code, 0, "the server left: {:?}", report.failure);
    let written = out.text();
    let mut ids: Vec<i64> = Vec::new();
    let mut answers = narthex::serde_json::Map::new();
    for line in written.lines().filter(|line| !line.trim().is_empty()) {
        let message: Value = narthex::serde_json::from_str(line).expect("one JSON-RPC message");
        let id = message["id"].as_i64().expect("an answer has an id");
        ids.push(id);
        answers.insert(id.to_string(), message);
    }
    // Every request is answered, in the order the client asked: the drain the
    // reference's transport needs is what this loop has by construction. The
    // reference's own arrival order is the order its concurrent calls finish,
    // which is why the fixture keys its answers by id instead.
    assert_eq!(ids, [1, 2, 3, 4, 5, 6, 7, 8]);
    let reference = fixture_json("protocol.json");
    for (id, answer) in &answers {
        assert_eq!(*answer, reference[id], "answer {id}");
    }
    assert_eq!(answers.len(), reference.as_object().expect("answers").len());
}

#[test]
fn console_output_goes_to_the_server_log() {
    // A command that only writes: what a body prints is the server's log, not
    // the client's stream, which carries the protocol and nothing else.
    let declared = App::builder("loud")
        .agent(Agent::new())
        .command(
            Command::new("shout")
                .summary("Shout.")
                .returns("str", &[])
                .answered(|host, _plan, _args| {
                    Box::pin(async move {
                        host.stderr().write(b"a shout\n");
                        host.stderr().flush();
                        Ok::<Value, Failure>(json!("shouted"))
                    })
                }),
        )
        .build();
    let out = BufferSink::new();
    let err = BufferSink::new();
    let env = HashMap::new();
    let source = ScriptSource::new([
        json!({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "loud_shout", "arguments": {}}}).to_string(),
    ]);
    let host = Native::new(&declared, &out, &err)
        .environ(&env)
        .input(&source);
    let words = ["agents".to_string(), "mcp".to_string()];
    let report = run_with(
        &host,
        &Line {
            argv: &words,
            env: &env,
        },
    );
    assert_eq!(report.exit_code, 0, "the server left: {:?}", report.failure);
    let written = out.text();
    let answered: Vec<Value> = written
        .lines()
        .filter(|line| !line.trim().is_empty())
        .map(|line| narthex::serde_json::from_str(line).expect("one JSON-RPC message"))
        .collect();
    assert_eq!(
        answered.len(),
        1,
        "one answer, and no console line: {written}"
    );
    assert_eq!(
        answered[0]["result"]["structuredContent"]["result"],
        json!("shouted")
    );
    assert_eq!(err.text(), "a shout\n");
}

/// An app whose exposed command needs a required secret cannot be served: a
/// client has no way to hand it one, so the reference refuses the tree at
/// startup rather than publishing a tool nothing can satisfy -- and so does
/// this face, in the reference's own words (task-98).
#[test]
fn an_exposed_required_secret_refuses_the_app_at_startup() {
    let declared = App::builder("demo")
        .help("A demo app.")
        .agent(Agent::new())
        .command(
            Command::new("whoami")
                .summary("Who the token says you are.")
                .returns("str", &[])
                .param(Param::option("token").secret().required(true))
                .handler("demo", "whoami", |_| async {
                    Ok::<Value, Failure>(json!("demo"))
                }),
        )
        .build();
    let node = &declared.document().node;
    // The tree does not build: what it carries is its problems and nothing
    // else, which is the shape the pipeline reports as a startup failure.
    assert!(node.full.is_none());
    assert_eq!(
        node.problems
            .iter()
            .map(|problem| problem.message.as_str())
            .collect::<Vec<_>>(),
        [
            "agents mcp: demo whoami needs the secret input 'token' and cannot be exposed; add mcp=False to the command or give the input a default"
        ]
    );
    // Nothing runs: the command is never reached, and the failure is the one
    // the declaration earned.
    let out = BufferSink::new();
    let err = BufferSink::new();
    let env = HashMap::new();
    let host = Native::new(&declared, &out, &err).environ(&env);
    let argv = vec!["whoami".to_string()];
    let report = run_with(
        &host,
        &Line {
            argv: &argv,
            env: &env,
        },
    );
    assert_eq!(report.exit_code, 1);
    assert!(report.records.is_empty());
    let text = out.text() + &err.text();
    assert!(text.contains("startup failed"), "{text}");
    assert!(text.contains("needs the secret input 'token'"), "{text}");
}

/// The command's own answer wins: `mcp(false)` keeps a command off the surface
/// even when it needs a secret, and the app that says so builds and serves
/// (task-98).
#[test]
fn a_command_that_hides_itself_keeps_the_app_buildable() {
    let declared = App::builder("demo")
        .help("A demo app.")
        .agent(Agent::new())
        .command(
            Command::new("whoami")
                .summary("Who the token says you are.")
                .returns("str", &[])
                .mcp(false)
                .param(Param::option("token").secret().required(true))
                .handler("demo", "whoami", |_| async {
                    Ok::<Value, Failure>(json!("demo"))
                }),
        )
        .build();
    let document = declared.document();
    assert!(document.node.full.is_some());
    assert!(document.node.problems.is_empty());
    let policy = declared
        .agent()
        .expect("the app declares an agent")
        .policy();
    let names: Vec<String> =
        narthex_core::agents::exposure::exposed_targets(&document.node, policy)
            .iter()
            .map(narthex_core::agents::tool_name)
            .collect();
    assert!(names.is_empty(), "{names:?}");
}
