//! The authoring surface and composition roots used by `cargo-narthex`.
//!
//! `ToolsApp` is the installed toolkit: its top-level commands are the same
//! fifteen names as the Python tools. `DogfoodApp` is a separate, test-only
//! composition root for the older macro examples; those examples are not
//! hidden aliases or extra commands on the public command line.

use narthex::{Builder, Commands, Schema, app, commands, ir};

use crate::context::{Failure, Value};
use crate::{commands as command_declarations, providers, settings};

pub struct ToolsApp;

/// The old authoring examples, kept outside the installed toolkit so the
/// public command set remains command-for-command identical to Python's.
#[app(
    name = "dogfood",
    help = "Exercise the Rust authoring macros.",
    commands
)]
pub struct DogfoodApp;

/// A custom input type whose name and conversion come from the derive.
#[derive(Schema)]
struct Filter {
    tag: String,
}

/// The installed toolkit's macro-declared version command.
struct ToolkitCommands;

#[commands]
impl ToolkitCommands {
    /// The installed version of narthex.
    #[command]
    async fn version(&self) -> Result<Value, Failure> {
        providers::version()
    }
}

/// The separate macro dogfood application's commands.
struct DogfoodCommands;

#[commands]
impl DogfoodCommands {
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

    /// Emit this dogfood application's contract-1 IR through `ir!`.
    #[command]
    async fn ir(&self) -> Result<Value, Failure> {
        Ok(ir!(<DogfoodApp as narthex::Application>::app()))
    }
}

impl narthex::Application for ToolsApp {
    fn app() -> narthex::App {
        let app = <ToolsApp as Commands>::commands(
            narthex::App::builder("narthex")
                .help("Build command-line tools: check one, start one, run one."),
        )
        .build();
        // The target loader is below the composition root. Register the
        // assembled document here rather than making it import ToolsApp.
        crate::target::set_own_document(app.document().clone());
        app
    }
}

impl Commands for ToolsApp {
    fn commands(builder: Builder) -> Builder {
        let builder = <ToolkitCommands as Commands>::commands(builder.version(settings::VERSION));
        command_declarations::toolkit(builder)
    }
}

impl Commands for DogfoodApp {
    fn commands(builder: Builder) -> Builder {
        <DogfoodCommands as Commands>::commands(
            builder
                .version(settings::VERSION)
                .command(command_declarations::declare(module_path!())),
        )
    }
}
