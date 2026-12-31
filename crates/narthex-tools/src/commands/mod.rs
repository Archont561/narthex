//! Command declarations owned by the tools command edge.
//!
//! Attribute-macro declarations remain in the composition root where they
//! dogfood the public authoring API. This module owns the native toolkit
//! commands and receives its source module from that root.

use narthex::{Builder, Command, Param, argument, option};

use crate::{providers, settings};

/// Declare the builder-based parameter-macro example.
pub(crate) fn declare(module: &str) -> Command {
    Command::new("declare")
        .summary("Demonstrate declarative parameter macros.")
        .param(option!(
            "count",
            r#type = "int",
            default = settings::DEFAULT_COUNT
        ))
        .param(argument!("text", "str"))
        .handler(module, "declare", |args| async move {
            let text = narthex::arg::<String>(&args, "text")?;
            let count = narthex::arg::<u32>(&args, "count")?;
            crate::providers::declare(text, count)
        })
}

/// Add the full native toolkit to the dogfood composition root. The old
/// examples stay available for compatibility; the fifteen Python toolkit
/// command names are all present here (including the existing `version`).
pub(crate) fn toolkit(builder: Builder) -> Builder {
    builder
        .command(add())
        .command(check())
        .command(clients())
        .command(commands())
        .command(deps())
        .command(docs())
        .command(doctor())
        .command(explain())
        .command(ir())
        .command(manifest())
        .command(new())
        .command(routes())
        .command(run())
        .command(test())
}

fn target_param() -> Param {
    Param::option("target")
        .default(".")
        .help("The native IR JSON file or project directory")
}

fn path_param() -> Param {
    Param::option("path")
        .default(".")
        .help("The project directory to inspect")
}

fn strict_param() -> Param {
    Param::option("strict")
        .r#type("bool")
        .default(false)
        .help("Validate the native IR strictly")
}

fn force_param() -> Param {
    Param::option("force")
        .r#type("bool")
        .default(false)
        .help("Overwrite files that already exist")
}

fn add() -> Command {
    Command::new("add")
        .summary("Add one command module to a Rust project.")
        .description("Write the command module, register it, and refresh the native IR.")
        .param(Param::argument("path").help("The command path, as users/search"))
        .param(
            Param::option("package")
                .r#type("str | None")
                .help("The Rust crate or source package"),
        )
        .param(force_param())
        .handler_plan(module_path!(), "add", |plan, args| async move {
            providers::add(plan, args)
        })
}

fn check() -> Command {
    Command::new("check")
        .summary("Check a native app and its project without running it.")
        .param(target_param())
        .param(path_param())
        .handler(module_path!(), "check", |args| async move {
            providers::check(args)
        })
}

fn clients() -> Command {
    Command::new("clients")
        .summary("Write a typed client for a native app.")
        .param(
            Param::option("lang")
                .default("python")
                .help("Target language: python, typescript or rust"),
        )
        .param(
            Param::option("out")
                .default(".")
                .help("Directory to write the client into"),
        )
        .param(target_param())
        .param(path_param())
        .param(force_param())
        .handler(module_path!(), "clients", |args| async move {
            providers::clients(args)
        })
}

fn commands() -> Command {
    Command::new("commands")
        .summary("List every command path of a native app.")
        .param(target_param())
        .param(path_param())
        .handler(module_path!(), "commands", |args| async move {
            providers::commands(args)
        })
}

fn deps() -> Command {
    Command::new("deps")
        .summary("Print the dependency graph of a native app.")
        .param(target_param())
        .param(path_param())
        .param(
            Param::option("why")
                .r#type("str | None")
                .help("Show only commands that ask for this dependency"),
        )
        .handler(module_path!(), "deps", |args| async move {
            providers::deps(args)
        })
}

fn docs() -> Command {
    Command::new("docs")
        .summary("Write the Markdown reference of a native app.")
        .param(target_param())
        .param(path_param())
        .param(
            Param::option("out")
                .r#type("str | None")
                .help("Write the reference here instead of to stdout"),
        )
        .handler(module_path!(), "docs", |args| async move {
            providers::docs(args)
        })
}

fn doctor() -> Command {
    Command::new("doctor")
        .summary("Say what the Rust toolchain found.")
        .param(
            Param::option("target")
                .r#type("str | None")
                .help("Also inspect a native IR target"),
        )
        .param(path_param())
        .handler(module_path!(), "doctor", |args| async move {
            providers::doctor(args)
        })
}

fn explain() -> Command {
    Command::new("explain")
        .summary("Say what a native command line would do without running it.")
        .param(
            Param::argument("line")
                .r#type("list[str]")
                .help("The command line to explain, as separate words")
                .variadic()
                .required(false),
        )
        .param(target_param())
        .param(path_param())
        .handler(module_path!(), "explain", |args| async move {
            providers::explain(args)
        })
}

fn ir() -> Command {
    Command::new("ir")
        .summary("Print the serializer's IR for a native app.")
        .param(target_param())
        .param(path_param())
        .param(strict_param())
        .handler(
            module_path!(),
            "ir",
            |args| async move { providers::ir(args) },
        )
}

fn manifest() -> Command {
    Command::new("manifest")
        .summary("Write or check the IR manifest of a native app.")
        .param(
            Param::option("check")
                .r#type("bool")
                .default(false)
                .help("Compare the file with the current IR instead of writing it"),
        )
        .param(
            Param::option("format")
                .default("narthex")
                .help("The document to write: narthex or opencli"),
        )
        .param(target_param())
        .param(path_param())
        .param(strict_param())
        .handler(module_path!(), "manifest", |args| async move {
            providers::manifest(args)
        })
}

fn new() -> Command {
    Command::new("new")
        .summary("Write a new native Rust command-line application.")
        .param(Param::argument("name").help("The project and command name"))
        .param(
            Param::option("directory")
                .r#type("str | None")
                .help("Where to write the project; ./<name> by default"),
        )
        .param(
            Param::option("package")
                .r#type("str | None")
                .help("The Rust crate name; dashes become underscores"),
        )
        .param(force_param())
        .handler_plan(module_path!(), "new", |plan, args| async move {
            providers::new(plan, args)
        })
}

fn routes() -> Command {
    Command::new("routes")
        .summary("Print the resolved command tree of a native app.")
        .param(target_param())
        .param(path_param())
        .handler(module_path!(), "routes", |args| async move {
            providers::routes(args)
        })
}

fn run() -> Command {
    Command::new("run")
        .summary("Run one command of a native app and exit with its code.")
        .param(Param::argument("target").help("The native executable or project directory"))
        .param(
            Param::option("args")
                .r#type("str | None")
                .help("The command line to run, as one shell-like string"),
        )
        .param(path_param())
        .handler(
            module_path!(),
            "run",
            |args| async move { providers::run(args) },
        )
}

fn test() -> Command {
    Command::new("test")
        .summary("Run the current Rust project's test suite.")
        .param(
            Param::option("args")
                .r#type("str | None")
                .help("Arguments to pass to cargo test"),
        )
        .handler(module_path!(), "test", |args| async move {
            providers::test(args)
        })
}
