//! The authoring surface and composition root used by `cargo-narthex`.
//!
//! The application retains the logical name `narthex`; only the installed Cargo
//! subcommand executable is renamed. This crate dogfoods the public macro APIs:
//! `#[app]` declares the application, while `#[commands]`, `#[command]`,
//! `#[option]`, `#[argument]`, and the `Schema` derive declare commands and
//! their inputs. Command behavior is provided through the provider boundary.

use narthex::{Builder, Commands, Schema, app, commands, ir};

use crate::context::{Failure, Value};
use crate::{commands as command_declarations, providers, settings};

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
        providers::version()
    }

    /// Echo text with an attribute-declared option.
    #[command]
    async fn echo(
        &self,
        #[argument] text: String,
        #[option(default = crate::settings::DEFAULT_PUNCTUATION)] punctuation: String,
    ) -> Result<Value, Failure> {
        providers::echo(text, punctuation)
    }

    /// Read a custom type through the Schema derive.
    #[command]
    async fn schema(
        &self,
        #[option(default = narthex::serde_json::json!({ "tag": crate::settings::DEFAULT_FILTER_TAG }))]
        filter: Filter,
    ) -> Result<Value, Failure> {
        providers::schema(filter.tag)
    }

    /// Return one of the framework's four public failure kinds.
    #[command]
    async fn failure(&self, #[argument] kind: String) -> Result<Value, Failure> {
        providers::failure(kind)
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
            builder
                .version(settings::VERSION)
                .command(command_declarations::declare(module_path!())),
        )
    }
}
