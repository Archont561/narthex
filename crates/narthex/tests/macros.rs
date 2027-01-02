//! The attribute macros produce the builder's IR (task-36): the same
//! app declared twice — once with `#[app]` + `#[commands]`, once with
//! the builder by hand — must serialise to the same bytes, doc
//! comments and custom types included (AC#1, AC#2, AC#4), and the
//! macro-declared command must run through the same seam the builder's
//! own tests run through.

// A `Failure` travels by value through every Result a body answers with
// — the same reason narthex allows it crate-wide.
#![cfg(feature = "macros")]
#![allow(clippy::result_large_err)]

#[cfg(feature = "cli")]
use std::collections::HashMap;

use std::path::Path;

use narthex::Application;
use narthex::failures::Failure;
#[cfg(feature = "cli")]
use narthex::host::BufferSink;
use narthex::serde_json::{Value, json, to_string};
use narthex::{App, Command, Param, Schema, app, commands};
#[cfg(feature = "cli")]
use narthex::{Line, Native, run_with};

/// One line of failure detail straight to the Actions annotation
/// channel, and the runway that shifts it into the gate's visible
/// window — the same seam `reference.rs` carries its detail through.
fn announce(message: &str) {
    if std::env::var_os("GITHUB_ACTIONS").is_some() {
        let encoded = message
            .replace('%', "%25")
            .replace('\r', "%0D")
            .replace('\n', "%0A");
        println!("::error title=task-36 macros::{encoded}");
    }
    eprintln!("{message}");
}

/// Run one test body and, if it panics, carry the payload where the
/// gate's annotation window can still see it.
fn guarded(context: &str, body: impl FnOnce()) {
    let outcome = std::panic::catch_unwind(std::panic::AssertUnwindSafe(body));
    if let Err(payload) = outcome {
        let detail = payload
            .downcast_ref::<String>()
            .cloned()
            .or_else(|| payload.downcast_ref::<&str>().map(|text| text.to_string()))
            .unwrap_or_else(|| "a non-string panic".to_string());
        announce(&format!("task-36 {context}: {detail}"));
        for runway in 0..6 {
            eprintln!("task-36 {context}: runway {runway}");
        }
        panic!("task-36 {context}: {detail}");
    }
}

/// The document as the comparison spells it: compact JSON, byte for
/// byte, the way `ir!`'s goldens compare (doc-30 §6).
///
/// Provenance is removed first. The macros record the file and the line each
/// command is written on (task-97), and the builder's own spelling of the same
/// app lives at different lines, so the two are compared as declarations --
/// what they say a command is, not where each one sits.
fn document_json(app: &App) -> String {
    to_string(&without_provenance(&app.document().to_value())).expect("the document serialises")
}

/// The document with the location keys removed at every depth.
fn without_provenance(value: &Value) -> Value {
    match value {
        Value::Object(map) => Value::Object(
            map.iter()
                .filter(|(key, _)| !matches!(key.as_str(), "file" | "line" | "source"))
                .map(|(key, value)| (key.clone(), without_provenance(value)))
                .collect(),
        ),
        Value::Array(items) => Value::Array(items.iter().map(without_provenance).collect()),
        other => other.clone(),
    }
}

/// A custom type in a signature: its IR name comes from the derive
/// (AC#4), its value from the same derive's `FromValue`.
#[derive(Schema)]
struct Filter {
    tag: String,
}

/// The app declared with the macros: one command with an option, an
/// argument and an `Option`, a doc comment as summary and description,
/// a second command carrying the custom parameter type.
#[app(name = "demo", version = "0.1.0", help = "A demo.", commands)]
struct MacroDemo;

#[commands]
impl MacroDemo {
    /// List the things.
    ///
    /// The long description: what the summary leaves out.
    #[command(returns = "str")]
    async fn show(
        &self,
        #[option(long, default = 20, help = "How many to list.")] limit: u32,
        #[argument] name: String,
        #[option] when: Option<String>,
    ) -> Result<Value, Failure> {
        Ok(json!({ "limit": limit, "name": name, "when": when }))
    }

    #[command]
    async fn search(&self, #[option] filter: Filter) -> Result<Value, Failure> {
        Ok(json!({ "tag": filter.tag }))
    }
}

/// The same app, spelled with the builder: what `#[app]` must have
/// expanded to, down to the strings the doc comment became.
fn builder_demo() -> App {
    App::builder("demo")
        .version("0.1.0")
        .help("A demo.")
        .command(
            Command::new("show")
                .summary("List the things.")
                .description("The long description: what the summary leaves out.")
                .returns("str", &[])
                .param(
                    Param::option("limit")
                        .r#type("int")
                        .default(20)
                        .help("How many to list."),
                )
                .param(Param::argument("name").r#type("str"))
                .param(Param::option("when").r#type("str | None"))
                .handler(module_path!(), "show", |_| async { Ok(Value::Null) }),
        )
        .command(
            Command::new("search")
                .param(Param::option("filter").r#type("Filter"))
                .handler(module_path!(), "search", |_| async { Ok(Value::Null) }),
        )
        .build()
}

/// The line of this file that `prefix` starts on: what a captured location has
/// to name, read from the source rather than guessed.
fn declared_line(prefix: &str) -> i64 {
    let source = Path::new(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .and_then(Path::parent)
        .expect("the workspace root")
        .join(file!());
    let text = std::fs::read_to_string(&source).expect("the test's own source");
    text.lines()
        .position(|text| text.trim_start().starts_with(prefix))
        .map(|index| index as i64 + 1)
        .expect("the declaration in the source")
}

/// A second app declared with the macros: one command that depends on a
/// provider, and the three declaration kinds that are not commands -- a before
/// hook, an after hook and a renderer. Kept apart from [`MacroDemo`] so the
/// byte comparison with its builder spelling stays a comparison of one app.
#[app(name = "provenance", commands)]
struct ProvenanceDemo;

#[commands]
impl ProvenanceDemo {
    /// Run it.
    #[command(returns = "str")]
    async fn grep(&self, #[depend(get_store)] store: String) -> Result<Value, Failure> {
        Ok(json!({ "store": store }))
    }

    #[before]
    async fn audit(
        &self,
        _args: narthex::serde_json::Map<String, Value>,
    ) -> Result<Value, Failure> {
        Ok(Value::Null)
    }

    #[after]
    async fn settle(
        &self,
        _args: narthex::serde_json::Map<String, Value>,
    ) -> Result<Value, Failure> {
        Ok(Value::Null)
    }

    #[renderer("Filter")]
    async fn draw(&self, _args: narthex::serde_json::Map<String, Value>) -> Result<Value, Failure> {
        Ok(Value::String("drawn".to_string()))
    }
}

/// AC#1, AC#2 and AC#6 for the declarations that are not commands: a hook, a
/// renderer and a dependency each carry the file and the line they are written
/// on, captured at the declaration and not at the macro or at `app()`.
#[test]
fn every_declaration_carries_where_it_is_written() {
    guarded("provenance-kinds", || {
        let document = <ProvenanceDemo as Application>::app().document().to_value();
        let file = file!();

        let hooks = document["hooks"].as_array().expect("the document's hooks");
        assert_eq!(hooks.len(), 2, "a before hook and an after hook");
        for (hook, prefix) in hooks.iter().zip(["async fn audit(", "async fn settle("]) {
            assert_eq!(hook["file"].as_str(), Some(file), "{}'s file", hook["name"]);
            assert_eq!(
                hook["line"].as_i64(),
                Some(declared_line(prefix)),
                "{}'s line",
                hook["name"]
            );
        }

        let renderers = document["renderers"]
            .as_array()
            .expect("the document's renderers");
        assert_eq!(renderers.len(), 1);
        assert_eq!(renderers[0]["file"].as_str(), Some(file));
        assert_eq!(
            renderers[0]["line"].as_i64(),
            Some(declared_line("async fn draw("))
        );

        let grep = document["commands"]
            .as_array()
            .expect("the document's commands")
            .iter()
            .find(|entry| entry["command"]["name"] == json!("grep"))
            .expect("the grep command");
        let depends = grep["command"]["depends"]
            .as_array()
            .expect("the command's dependencies");
        assert_eq!(depends.len(), 1);
        assert_eq!(depends[0]["name"], json!("get_store"));
        assert_eq!(depends[0]["file"].as_str(), Some(file));
        assert_eq!(
            depends[0]["line"].as_i64(),
            Some(declared_line("async fn grep(")),
            "the provider name's line, which is the declaration's"
        );
    });
}

/// AC#1, AC#2 and AC#6: the macro records where the command is written --
/// the file this test is in, and the line `async fn show(` starts on: not the
/// line of the `#[command]` attribute above it, and not the call site of
/// `app()`.
#[test]
fn the_macro_records_where_the_command_is_declared() {
    guarded("provenance", || {
        let document = <MacroDemo as Application>::app().document().to_value();
        let commands = document["commands"]
            .as_array()
            .expect("the document lists its commands");
        let show = commands
            .iter()
            .find(|entry| entry["command"]["name"] == json!("show"))
            .expect("the show command");
        let command = &show["command"];
        assert_eq!(
            command["file"].as_str(),
            Some(file!()),
            "the declaration's own file, not the macro's"
        );
        let line = command["line"].as_i64().expect("the declaration's line");
        let declared = declared_line("async fn show(");
        if line != declared {
            announce(&format!(
                "task-97 provenance: line {line}, the declaration is on {declared}"
            ));
        }
        assert_eq!(line, declared, "the line the fn is written on");
    });
}

/// AC#1 and AC#2: the macro-declared app and the builder's own spell
/// one document — same bytes, and the doc comment's two halves are in
/// them.
#[test]
fn the_macros_produce_the_builders_ir() {
    guarded("parity", || {
        let from_macros = <MacroDemo as Application>::app();
        let from_builder = builder_demo();
        let macros_json = document_json(&from_macros);
        let builder_json = document_json(&from_builder);
        if macros_json != builder_json {
            announce(&format!(
                "the documents differ:\nmacro: {macros_json}\nbuilder: {builder_json}"
            ));
        }
        assert_eq!(macros_json, builder_json, "one document, two spellings");
        assert!(
            macros_json.contains("\"summary\":\"List the things.\""),
            "the doc comment's first line is the summary"
        );
        assert!(
            macros_json
                .contains("\"description\":\"The long description: what the summary leaves out.\""),
            "the doc comment beyond its first line is the description"
        );
        assert!(
            macros_json.contains("\"type\":\"Filter\""),
            "a custom parameter type is spelled by its Schema"
        );
    });
}

/// An app without a commands block: `#[app]` alone is the builder
/// alone.
#[test]
fn an_app_without_commands_is_the_bare_builder() {
    guarded("bare", || {
        let from_macros = <Bare as Application>::app();
        let from_builder = App::builder("bare").build();
        assert_eq!(
            document_json(&from_macros),
            document_json(&from_builder),
            "a marker struct and an empty builder spell one document"
        );
    });
}

/// The app with no `commands` flag (AC#1's other half).
#[app(name = "bare")]
struct Bare;

/// AC#3's runtime half: the macro-declared command runs — its option,
/// its argument and its absent `Option` all through the binder and the
/// body the expansion filed.
#[cfg(feature = "cli")]
#[test]
fn the_macro_app_runs_its_command() {
    guarded("run", || {
        let app = <MacroDemo as Application>::app();
        let out = BufferSink::new();
        let err = BufferSink::new();
        let host = Native::new(&app, &out, &err);
        let argv: Vec<String> = ["show", "--limit", "5", "things"]
            .into_iter()
            .map(String::from)
            .collect();
        let report = run_with(
            &host,
            &Line {
                argv: &argv,
                env: &HashMap::new(),
            },
        );
        let expected = vec![json!({ "limit": 5, "name": "things", "when": null })];
        if i64::from(report.exit_code) != 0 || report.records != expected {
            announce(&format!(
                "the run: exit={} records={:?} stdout={:?} stderr={:?}",
                report.exit_code,
                report.records,
                out.text(),
                err.text(),
            ));
        }
        assert_eq!(i64::from(report.exit_code), 0, "the command exits 0");
        assert_eq!(report.records, expected, "the body answered the run");
    });
}

/// A command that writes receives the invocation's plan, just like the
/// builder's `handler_plan`, without exposing the plan as a CLI parameter.
#[app(name = "planned", commands)]
struct PlannedDemo;

#[commands]
impl PlannedDemo {
    /// Write a value.
    #[command(plan)]
    async fn write(
        &self,
        plan: narthex::host::Plan,
        #[argument] value: String,
    ) -> Result<Value, Failure> {
        let written = plan
            .step(format!("write {value}"), || Ok::<(), Failure>(()))
            .transpose()?;
        Ok(json!({ "value": value, "written": written.is_some() }))
    }
}

fn builder_planned_demo() -> App {
    App::builder("planned")
        .command(
            Command::new("write")
                .summary("Write a value.")
                .param(Param::argument("value").r#type("str"))
                .handler_plan(module_path!(), "write", |plan, args| async move {
                    let value = narthex::arg::<String>(&args, "value")?;
                    let written = plan
                        .step(format!("write {value}"), || Ok::<(), Failure>(()))
                        .transpose()?;
                    Ok(json!({ "value": value, "written": written.is_some() }))
                }),
        )
        .build()
}

#[test]
fn planned_commands_have_the_builder_ir() {
    guarded("planned parity", || {
        assert_eq!(
            document_json(&<PlannedDemo as Application>::app()),
            document_json(&builder_planned_demo()),
            "plan injection changes the handler, not the command declaration"
        );
    });
}

/// An app that declares an agent surface with the macro: `agent` on `#[app]`
/// mounts the group, and `mcp = false` on a handler keeps that one command off
/// it -- the builder's `Command::mcp(false)`, spelled where the command is
/// written (task-98).
#[app(name = "demo", help = "A demo.", agent, commands)]
struct AgentDemo;

#[commands]
impl AgentDemo {
    /// An open command.
    #[command]
    async fn open(&self) -> Result<Value, Failure> {
        Ok(json!("open"))
    }

    /// Who the token says you are.
    // A required secret cannot be handed to a tool, so this one is not on
    // the surface: `mcp = false` is the answer, not a defaulted token.
    #[command(mcp = false)]
    async fn whoami(
        &self,
        #[option(secret, required = true)] token: String,
    ) -> Result<Value, Failure> {
        Ok(json!(token.len()))
    }
}

#[test]
fn a_command_can_keep_itself_off_the_agent_surface() {
    guarded("agent surface", || {
        let app = <AgentDemo as Application>::app();
        let document = app.document();
        // The app builds: the one command that needs a secret said so itself.
        assert!(document.node.full.is_some());
        let mine = document
            .node
            .full
            .as_ref()
            .expect("the app builds")
            .commands
            .iter()
            .find(|mount| mount.name == "whoami")
            .expect("the command is declared");
        assert_eq!(mine.command.mcp, Some(false));
        // And the projection agrees with the declaration: one tool, `open`.
        let policy = app.agent().expect("the app declares an agent").policy();
        let names: Vec<String> =
            narthex_core::agents::exposure::exposed_targets(&document.node, policy)
                .iter()
                .map(narthex_core::agents::tool_name)
                .collect();
        assert_eq!(names, ["demo_open"]);
    });
}
