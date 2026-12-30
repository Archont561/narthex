//! The authoring surface used by the `narthex-tools` binary.
//!
//! This crate dogfoods the public macro APIs. `#[app]` declares the application,
//! while `#[commands]`, `#[command]`, `#[option]`, `#[argument]`, and the
//! `Schema` derive declare commands and their inputs. The expansions remain
//! builder calls. Declarative macros cover parameter construction, IR output,
//! failures, the process entry, and the buffered tests below.

use narthex::failures::Failure;
use narthex::serde_json::{Value, json};
use narthex::{
    Builder, Command, Commands, Schema, app, argument, commands, conflict, ir, not_found, option,
    refused, usage_error,
};

#[app(
    name = "narthex",
    help = "Build command-line tools: check one, start one, run one.",
    commands
)]
pub struct ToolsApp;

/// A custom input type whose name and conversion come from the derive.
#[derive(Schema)]
struct Filter {
    tag: String,
}

/// The attribute-macro command declarations. Keeping this marker separate
/// lets the `Commands for ToolsApp` impl add Cargo's version without
/// duplicating it as a literal in `#[app]`.
struct ToolsCommands;

#[commands]
impl ToolsCommands {
    /// The installed version of narthex.
    #[command]
    async fn version(&self) -> Result<Value, Failure> {
        Ok(json!(env!("CARGO_PKG_VERSION")))
    }

    /// Echo text with an attribute-declared option.
    #[command]
    async fn echo(
        &self,
        #[argument] text: String,
        #[option(default = "world")] punctuation: String,
    ) -> Result<Value, Failure> {
        Ok(json!({ "text": text, "punctuation": punctuation }))
    }

    /// Read a custom type through the Schema derive.
    #[command]
    async fn schema(
        &self,
        #[option(default = narthex::serde_json::json!({ "tag": "default" }))] filter: Filter,
    ) -> Result<Value, Failure> {
        Ok(json!({ "tag": filter.tag }))
    }

    /// Return one of the framework's four public failure kinds.
    #[command]
    async fn failure(&self, #[argument] kind: String) -> Result<Value, Failure> {
        match kind.as_str() {
            "usage" => Err(usage_error!("usage failure")),
            "refused" => Err(refused!("refused failure")),
            "not_found" => Err(not_found!("not found failure")),
            "conflict" => Err(conflict!("conflict failure")),
            _ => Err(usage_error!("unknown failure kind: {}", kind)),
        }
    }

    /// Emit this application's contract-1 IR through `ir!`.
    #[command]
    async fn ir(&self) -> Result<Value, Failure> {
        Ok(ir!(<ToolsApp as narthex::Application>::app()))
    }
}

impl Commands for ToolsApp {
    fn commands(builder: Builder) -> Builder {
        <ToolsCommands as Commands>::commands(
            builder.version(env!("CARGO_PKG_VERSION")).command(
                Command::new("declare")
                    .summary("Demonstrate declarative parameter macros.")
                    .param(option!("count", r#type = "int", default = 1))
                    .param(argument!("text", "str"))
                    .handler(module_path!(), "declare", |args| async move {
                        let text = narthex::arg::<String>(&args, "text")?;
                        let count = narthex::arg::<u32>(&args, "count")?;
                        Ok::<Value, Failure>(json!({ "text": text, "count": count }))
                    }),
            ),
        )
    }
}

#[cfg(test)]
mod tests {
    use super::ToolsApp;
    use narthex::serde_json::{Value, json};

    fn run(argv: &[&str]) -> (i32, Vec<Value>, String, String) {
        narthex::assert_run!(<ToolsApp as narthex::Application>::app(), argv)
    }

    #[test]
    fn assert_run_checks_the_macro_declared_version_command() {
        narthex::assert_run!(
            <ToolsApp as narthex::Application>::app(),
            ["version"],
            0,
            vec![json!(env!("CARGO_PKG_VERSION"))],
            format!("{}\n", env!("CARGO_PKG_VERSION")),
            ""
        );
    }

    #[test]
    fn attribute_and_declarative_parameter_macros_run() {
        let (code, records, _, _) = run(&["echo", "hello"]);
        assert_eq!(code, 0);
        assert_eq!(
            records,
            vec![json!({ "text": "hello", "punctuation": "world" })]
        );

        let (code, records, _, _) = run(&["declare", "--count", "3", "hello"]);
        assert_eq!(code, 0);
        assert_eq!(records, vec![json!({ "text": "hello", "count": 3 })]);
    }

    #[test]
    fn schema_and_ir_macros_are_exercised() {
        let (code, records, _, _) = run(&["schema"]);
        assert_eq!(code, 0);
        assert_eq!(records, vec![json!({ "tag": "default" })]);

        let (code, records, _, _) = run(&["ir"]);
        assert_eq!(code, 0);
        assert_eq!(records.len(), 1);
        assert_eq!(records[0]["ir"], 1);
    }

    #[test]
    fn failure_macros_use_their_framework_exit_codes() {
        for (kind, expected, message) in [
            ("usage", 2, "usage failure"),
            ("refused", 3, "refused failure"),
            ("not_found", 4, "not found failure"),
            ("conflict", 5, "conflict failure"),
        ] {
            let (code, _, _, err) = run(&["failure", kind]);
            assert_eq!(code, expected, "{kind}");
            assert!(err.contains(message), "{kind}: {err}");
        }
    }
}
