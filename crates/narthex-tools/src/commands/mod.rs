//! Command declarations owned by the tools command edge.
//!
//! Attribute-macro declarations remain in the composition root where they
//! dogfood the public authoring API. This module owns the native toolkit
//! commands and receives its source module from that root.

use std::path::PathBuf;

use narthex::failures::Failure;
use narthex::serde_json::{Map, Value, json};
use narthex::{Builder, Command, Param, argument, option};

use crate::services::{self, diagnostics};
use crate::{settings, target};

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

fn optional_string(args: &Map<String, Value>, name: &str) -> Result<Option<String>, Failure> {
    narthex::arg::<Option<String>>(args, name)
}

fn string(args: &Map<String, Value>, name: &str) -> Result<String, Failure> {
    narthex::arg::<String>(args, name)
}

fn boolean(args: &Map<String, Value>, name: &str) -> Result<bool, Failure> {
    narthex::arg::<bool>(args, name)
}

fn cwd() -> PathBuf {
    std::env::current_dir().unwrap_or_else(|_| PathBuf::from("."))
}

fn json_requested() -> bool {
    std::env::args().any(|arg| arg == "--json" || arg.starts_with("--json="))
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
            let path = string(&args, "path")?;
            let package = optional_string(&args, "package")?;
            let force = boolean(&args, "force")?;
            let root = cwd();
            let command = services::scaffold::plan_add(&path, &root, package.as_deref(), force)?;
            let relative = command.relative().to_string();
            let written = plan
                .step(format!("write {relative}"), || {
                    services::scaffold::write_add(&command, force)
                })
                .transpose()?;
            if let Some(destinations) = written {
                for destination in destinations {
                    eprintln!("wrote {}", destination.display());
                }
            }
            Ok(Value::Null)
        })
}

fn check() -> Command {
    Command::new("check")
        .summary("Check a native app and its project without running it.")
        .param(target_param())
        .param(path_param())
        .handler(module_path!(), "check", |args| async move {
            let target_name = string(&args, "target")?;
            let path = string(&args, "path")?;
            let loaded = target::load_or_own(&target_name, &path)?;
            let stored = target::manifest_path(&path);
            let report = diagnostics::check(&loaded.document, Some(&stored), &loaded.root);
            // Keep the report as the command's record. A failing report uses a
            // silent exit carrying that record, so the pipeline writes it before
            // returning status 1 instead of printing a second error report.
            let value = if json_requested() {
                report.record()
            } else {
                Value::String(report.text())
            };
            if report.ok() {
                Ok(value)
            } else {
                Err(Failure::exiting_with_records(1, vec![value]))
            }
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
            let language = string(&args, "lang")?;
            if !["python", "typescript", "rust"].contains(&language.as_str()) {
                return Err(
                    Failure::conflict(format!("unknown target language '{language}'"))
                        .with_hint("choose one of python, rust, typescript"),
                );
            }
            let out = string(&args, "out")?;
            let target_name = string(&args, "target")?;
            let path = string(&args, "path")?;
            let force = boolean(&args, "force")?;
            let loaded = target::load(&target_name, &path)?;
            let generated = services::clients::generate(&loaded.document, &language)?;
            let destination = cwd().join(out).join(generated.filename);
            if destination.exists() && !force {
                return Err(Failure::conflict(format!(
                    "{} is already there",
                    destination.display()
                ))
                .with_hint("pass --force to replace it, or --out to write somewhere else"));
            }
            if let Some(parent) = destination.parent() {
                std::fs::create_dir_all(parent).map_err(|error| {
                    Failure::internal(format!("cannot create {}: {error}", parent.display()))
                })?;
            }
            std::fs::write(&destination, generated.text).map_err(|error| {
                Failure::internal(format!("cannot write {}: {error}", destination.display()))
            })?;
            eprintln!("wrote {}", destination.display());
            Ok(Value::Null)
        })
}

fn commands() -> Command {
    Command::new("commands")
        .summary("List every command path of a native app.")
        .param(target_param())
        .param(path_param())
        .handler(module_path!(), "commands", |args| async move {
            let target_name = string(&args, "target")?;
            let path = string(&args, "path")?;
            let loaded = target::load_or_own(&target_name, &path)?;
            Ok(services::ir::paths(&loaded.document))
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
            let target_name = string(&args, "target")?;
            let path = string(&args, "path")?;
            let why = optional_string(&args, "why")?;
            let loaded = target::load_or_own(&target_name, &path)?;
            Ok(services::ir::dependencies(&loaded.document, why.as_deref()))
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
            let target_name = string(&args, "target")?;
            let path = string(&args, "path")?;
            let out = optional_string(&args, "out")?;
            let loaded = target::load_or_own(&target_name, &path)?;
            let text = services::ir::reference(&loaded.document);
            if let Some(out) = out {
                let destination = cwd().join(out);
                if let Some(parent) = destination.parent() {
                    std::fs::create_dir_all(parent).map_err(|error| {
                        Failure::internal(format!("cannot create {}: {error}", parent.display()))
                    })?;
                }
                std::fs::write(&destination, text).map_err(|error| {
                    Failure::internal(format!("cannot write {}: {error}", destination.display()))
                })?;
                eprintln!("wrote {}", destination.display());
                Ok(Value::Null)
            } else {
                Ok(Value::String(text))
            }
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
            let target_name = optional_string(&args, "target")?;
            let path = string(&args, "path")?;
            let loaded = match target_name {
                Some(target_name) => {
                    let loaded = target::load(&target_name, &path)?;
                    Some(diagnostics::LoadedDoctorTarget {
                        document: loaded.document,
                        manifest: loaded.manifest,
                    })
                }
                None => None,
            };
            Ok(diagnostics::doctor(loaded.as_ref()))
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
            let line = narthex::arg::<Vec<String>>(&args, "line")?;
            let target_name = string(&args, "target")?;
            let path = string(&args, "path")?;
            let loaded = target::load_or_own(&target_name, &path)?;
            let env = std::env::vars().collect();
            services::ir::explain(&loaded.document, &line, &env)
        })
}

fn ir() -> Command {
    Command::new("ir")
        .summary("Print the serializer's IR for a native app.")
        .param(target_param())
        .param(path_param())
        .param(strict_param())
        .handler(module_path!(), "ir", |args| async move {
            let target_name = string(&args, "target")?;
            let path = string(&args, "path")?;
            let strict = boolean(&args, "strict")?;
            let loaded = target::load_or_own(&target_name, &path)?;
            if strict {
                services::ir::strict(&loaded.document)?;
            }
            Ok(Value::String(loaded.document.to_manifest()))
        })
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
            let check = boolean(&args, "check")?;
            let format = string(&args, "format")?;
            let target_name = string(&args, "target")?;
            let path = string(&args, "path")?;
            let strict = boolean(&args, "strict")?;
            if format != "narthex" && format != "opencli" {
                return Err(Failure::usage(format!("unknown format '{format}'"))
                    .with_hint("the formats are narthex, opencli"));
            }
            if check && format != "narthex" {
                return Err(Failure::usage("--check compares the narthex manifest only")
                    .with_hint("drop --format to check the manifest, or drop --check to write an OpenCLI document"));
            }
            let loaded = target::load_or_own(&target_name, &path)?;
            if check {
                let stored = target::manifest_path(&path);
                if stored.is_file() {
                    let written = std::fs::read_to_string(&stored).map_err(|error| {
                        Failure::internal(format!("cannot read {}: {error}", stored.display()))
                    })?;
                    if let Some(difference) = services::ir::manifest_difference(&written, &loaded.document) {
                        return Err(Failure::conflict(format!(
                            "the manifest is stale: {difference}"
                        ))
                        .with_hint("run cargo narthex manifest to write it"));
                    }
                }
                return Ok(Value::Null);
            }
            if strict {
                services::ir::strict(&loaded.document)?;
            }
            if format == "opencli" {
                Ok(services::ir::opencli(&loaded.document, settings::VERSION))
            } else {
                Ok(Value::String(loaded.document.to_manifest()))
            }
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
            let name = string(&args, "name")?;
            let directory = optional_string(&args, "directory")?;
            let package = optional_string(&args, "package")?;
            let force = boolean(&args, "force")?;
            let tool = services::scaffold::plan_new(
                &name,
                directory.as_deref(),
                package.as_deref(),
                &cwd(),
            )?;
            let existing = tool.existing();
            if !existing.is_empty() && !force {
                return Err(Failure::conflict(format!(
                    "{} already exists",
                    tool.root.join(&existing[0]).display()
                ))
                .with_hint("pass --force to overwrite it"));
            }
            let root = tool.root.clone();
            let file_names = tool.file_names();
            let package_name = tool.package.clone();
            let project_name = tool.name.clone();
            let count = plan
                .step(
                    format!(
                        "write {} file(s) under {}",
                        file_names.len(),
                        root.display()
                    ),
                    || services::scaffold::write_new(&tool, force),
                )
                .transpose()?
                .unwrap_or(0);
            if !plan.dry_run() {
                eprintln!("wrote {count} files under {}", root.display());
                eprintln!("  cd {} && cargo run -- hello --name Ada", root.display());
            }
            Ok(json!({
                "name": project_name,
                "package": package_name,
                "directory": root.to_string_lossy(),
                "files": file_names,
            }))
        })
}

fn routes() -> Command {
    Command::new("routes")
        .summary("Print the resolved command tree of a native app.")
        .param(target_param())
        .param(path_param())
        .handler(module_path!(), "routes", |args| async move {
            let target_name = string(&args, "target")?;
            let path = string(&args, "path")?;
            let loaded = target::load_or_own(&target_name, &path)?;
            Ok(services::ir::routes(&loaded.document))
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
        .handler(module_path!(), "run", |args| async move {
            let target_name = string(&args, "target")?;
            let args_line = optional_string(&args, "args")?;
            let path = string(&args, "path")?;
            services::process::run_native(&target_name, args_line.as_deref(), &path)?;
            Ok(Value::Null)
        })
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
            let args_line = optional_string(&args, "args")?;
            services::process::run_tests(args_line.as_deref(), ".")?;
            Ok(Value::Null)
        })
}
