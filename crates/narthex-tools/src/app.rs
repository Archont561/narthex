//! The installed Rust developer-tools application.
//!
//! `ToolsApp` is the composition root used by `cargo-narthex`. It is declared
//! with the public attribute macros just like a third-party application: the
//! app metadata and its `Commands` implementation are dogfood, while command
//! bodies remain behind the existing provider/service boundaries.

use narthex::host::Plan;
use narthex::{app, commands};

use crate::context::{Failure, Value};
use crate::{providers, settings};

/// The installed toolkit. Its fifteen public commands are declared by the
/// `#[commands] impl ToolsApp` block in this module; no separate dogfood app is
/// mounted on this command line.
#[app(
    name = "narthex",
    version = settings::VERSION,
    help = "Build command-line tools: check one, start one, run one.",
    commands,
    on_build = crate::target::set_own_document
)]
pub struct ToolsApp;

/// The installed toolkit's decorator-declared commands. Keeping this as one
/// inherent impl gives `ToolsApp` one macro-generated `Commands` implementation.
#[commands(module = "cargo_narthex::commands")]
impl ToolsApp {
    /// The installed version of narthex.
    // The version command historically lives in the composition root; its
    // explicit module keeps the serialized IR path unchanged.
    #[command(module = "cargo_narthex::app")]
    async fn version(&self) -> Result<Value, Failure> {
        providers::version()
    }

    /// Add one command module to a Rust project.
    ///
    /// Write the command module, register it, and refresh the native IR.
    #[command(plan)]
    async fn add(
        &self,
        plan: Plan,
        #[argument(help = "The command path, as users/search")] path: String,
        #[option(help = "The Rust crate or source package")] package: Option<String>,
        #[option(default = false, help = "Overwrite files that already exist")] force: bool,
    ) -> Result<Value, Failure> {
        providers::add(plan, path, package, force)
    }

    /// Check a native app and its project without running it.
    #[command]
    async fn check(
        &self,
        #[option(default = ".", help = "The native IR JSON file or project directory")]
        target: String,
        #[option(default = ".", help = "The project directory to inspect")] path: String,
    ) -> Result<Value, Failure> {
        providers::check(target, path)
    }

    /// Write a typed client for a native app.
    #[command]
    async fn clients(
        &self,
        #[option(
            default = "python",
            help = "Target language: python, typescript or rust"
        )]
        lang: String,
        #[option(default = ".", help = "Directory to write the client into")] out: String,
        #[option(default = ".", help = "The native IR JSON file or project directory")]
        target: String,
        #[option(default = ".", help = "The project directory to inspect")] path: String,
        #[option(default = false, help = "Overwrite files that already exist")] force: bool,
    ) -> Result<Value, Failure> {
        providers::clients(lang, out, target, path, force)
    }

    /// List every command path of a native app.
    #[command]
    async fn commands(
        &self,
        #[option(default = ".", help = "The native IR JSON file or project directory")]
        target: String,
        #[option(default = ".", help = "The project directory to inspect")] path: String,
    ) -> Result<Value, Failure> {
        providers::commands(target, path)
    }

    /// Print the dependency graph of a native app.
    #[command]
    async fn deps(
        &self,
        #[option(default = ".", help = "The native IR JSON file or project directory")]
        target: String,
        #[option(default = ".", help = "The project directory to inspect")] path: String,
        #[option(help = "Show only commands that ask for this dependency")] why: Option<String>,
    ) -> Result<Value, Failure> {
        providers::deps(target, path, why)
    }

    /// Write the Markdown reference of a native app.
    #[command]
    async fn docs(
        &self,
        #[option(default = ".", help = "The native IR JSON file or project directory")]
        target: String,
        #[option(default = ".", help = "The project directory to inspect")] path: String,
        #[option(help = "Write the reference here instead of to stdout")] out: Option<String>,
    ) -> Result<Value, Failure> {
        providers::docs(target, path, out)
    }

    /// Say what the Rust toolchain found.
    #[command]
    async fn doctor(
        &self,
        #[option(help = "Also inspect a native IR target")] target: Option<String>,
        #[option(default = ".", help = "The project directory to inspect")] path: String,
    ) -> Result<Value, Failure> {
        providers::doctor(target, path)
    }

    /// Say what a native command line would do without running it.
    #[command]
    async fn explain(
        &self,
        #[argument(
            help = "The command line to explain, as separate words",
            variadic,
            required = false
        )]
        line: Vec<String>,
        #[option(default = ".", help = "The native IR JSON file or project directory")]
        target: String,
        #[option(default = ".", help = "The project directory to inspect")] path: String,
    ) -> Result<Value, Failure> {
        providers::explain(line, target, path)
    }

    /// Print the serializer's IR for a native app.
    #[command]
    async fn ir(
        &self,
        #[option(default = ".", help = "The native IR JSON file or project directory")]
        target: String,
        #[option(default = ".", help = "The project directory to inspect")] path: String,
        #[option(default = false, help = "Validate the native IR strictly")] strict: bool,
    ) -> Result<Value, Failure> {
        providers::ir(target, path, strict)
    }

    /// Write or check the IR manifest of a native app.
    #[command]
    async fn manifest(
        &self,
        #[option(
            default = false,
            help = "Compare the file with the current IR instead of writing it"
        )]
        check: bool,
        #[option(
            default = "narthex",
            help = "The document to write: narthex or opencli"
        )]
        format: String,
        #[option(default = ".", help = "The native IR JSON file or project directory")]
        target: String,
        #[option(default = ".", help = "The project directory to inspect")] path: String,
        #[option(default = false, help = "Validate the native IR strictly")] strict: bool,
    ) -> Result<Value, Failure> {
        providers::manifest(check, format, target, path, strict)
    }

    /// Write a new native Rust command-line application.
    #[command(plan)]
    // This is a CLI declaration named for the command, not a constructor.
    #[allow(clippy::new_ret_no_self)]
    async fn new(
        plan: Plan,
        #[argument(help = "The project and command name")] name: String,
        #[option(help = "Where to write the project; ./<name> by default")] directory: Option<
            String,
        >,
        #[option(help = "The Rust crate name; dashes become underscores")] package: Option<String>,
        #[option(default = false, help = "Overwrite files that already exist")] force: bool,
    ) -> Result<Value, Failure> {
        providers::new(plan, name, directory, package, force)
    }

    /// Print the resolved command tree of a native app.
    #[command]
    async fn routes(
        &self,
        #[option(default = ".", help = "The native IR JSON file or project directory")]
        target: String,
        #[option(default = ".", help = "The project directory to inspect")] path: String,
    ) -> Result<Value, Failure> {
        providers::routes(target, path)
    }

    /// Run one command of a native app and exit with its code.
    #[command]
    async fn run(
        &self,
        #[argument(help = "The native executable or project directory")] target: String,
        #[option(help = "The command line to run, as one shell-like string")] args: Option<String>,
        #[option(default = ".", help = "The project directory to inspect")] path: String,
    ) -> Result<Value, Failure> {
        providers::run(target, args, path)
    }

    /// Run the current Rust project's test suite.
    #[command]
    async fn test(
        &self,
        #[option(help = "Arguments to pass to cargo test")] args: Option<String>,
    ) -> Result<Value, Failure> {
        providers::test(args)
    }
}
