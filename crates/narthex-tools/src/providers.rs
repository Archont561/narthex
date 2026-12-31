//! Command-facing providers and dependency factories.
//!
//! Commands depend on this boundary rather than importing services, targets,
//! or adapters directly. The provider functions compose the pure services with
//! the public-failure adapter while preserving the runtime handler contract.

use std::path::PathBuf;

use narthex::failures::Failure;
use narthex::host::Plan;
use narthex::serde_json::{Map, Value, json};
use path_macro::path;

use crate::context::CommandResult;
use crate::services::{self, diagnostics};
use crate::{adapters, settings, target};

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

pub(crate) fn add(plan: Plan, args: Map<String, Value>) -> CommandResult {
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
}

pub(crate) fn check(args: Map<String, Value>) -> CommandResult {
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
}

pub(crate) fn clients(args: Map<String, Value>) -> CommandResult {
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
    let destination = path!(cwd() / out / generated.filename);
    if destination.exists() && !force {
        return Err(
            Failure::conflict(format!("{} is already there", destination.display()))
                .with_hint("pass --force to replace it, or --out to write somewhere else"),
        );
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
}

pub(crate) fn commands(args: Map<String, Value>) -> CommandResult {
    let target_name = string(&args, "target")?;
    let path = string(&args, "path")?;
    let loaded = target::load_or_own(&target_name, &path)?;
    Ok(services::ir::paths(&loaded.document))
}

pub(crate) fn deps(args: Map<String, Value>) -> CommandResult {
    let target_name = string(&args, "target")?;
    let path = string(&args, "path")?;
    let why = optional_string(&args, "why")?;
    let loaded = target::load_or_own(&target_name, &path)?;
    Ok(services::ir::dependencies(&loaded.document, why.as_deref()))
}

pub(crate) fn docs(args: Map<String, Value>) -> CommandResult {
    let target_name = string(&args, "target")?;
    let path = string(&args, "path")?;
    let out = optional_string(&args, "out")?;
    let loaded = target::load_or_own(&target_name, &path)?;
    let text = services::ir::reference(&loaded.document);
    if let Some(out) = out {
        let destination = path!(cwd() / out);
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
}

pub(crate) fn doctor(args: Map<String, Value>) -> CommandResult {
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
}

pub(crate) fn explain(args: Map<String, Value>) -> CommandResult {
    let line = narthex::arg::<Vec<String>>(&args, "line")?;
    let target_name = string(&args, "target")?;
    let path = string(&args, "path")?;
    let loaded = target::load_or_own(&target_name, &path)?;
    let env = std::env::vars().collect();
    services::ir::explain(&loaded.document, &line, &env)
}

pub(crate) fn ir(args: Map<String, Value>) -> CommandResult {
    let target_name = string(&args, "target")?;
    let path = string(&args, "path")?;
    let strict = boolean(&args, "strict")?;
    let loaded = target::load_or_own(&target_name, &path)?;
    if strict {
        services::ir::strict(&loaded.document)?;
    }
    Ok(Value::String(loaded.document.to_manifest()))
}

pub(crate) fn manifest(args: Map<String, Value>) -> CommandResult {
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
        return Err(
            Failure::usage("--check compares the narthex manifest only").with_hint(
                "drop --format to check the manifest, or drop --check to write an OpenCLI document",
            ),
        );
    }
    let loaded = target::load_or_own(&target_name, &path)?;
    if check {
        let stored = target::manifest_path(&path);
        if stored.is_file() {
            let written = std::fs::read_to_string(&stored).map_err(|error| {
                Failure::internal(format!("cannot read {}: {error}", stored.display()))
            })?;
            if let Some(difference) = services::ir::manifest_difference(&written, &loaded.document)
            {
                return Err(
                    Failure::conflict(format!("the manifest is stale: {difference}"))
                        .with_hint("run cargo narthex manifest to write it"),
                );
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
}

pub(crate) fn new(plan: Plan, args: Map<String, Value>) -> CommandResult {
    let name = string(&args, "name")?;
    let directory = optional_string(&args, "directory")?;
    let package = optional_string(&args, "package")?;
    let force = boolean(&args, "force")?;
    let tool =
        services::scaffold::plan_new(&name, directory.as_deref(), package.as_deref(), &cwd())?;
    let existing = tool.existing();
    if !existing.is_empty() && !force {
        return Err(Failure::conflict(format!(
            "{} already exists",
            path!(tool.root / &existing[0]).display()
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
}

pub(crate) fn routes(args: Map<String, Value>) -> CommandResult {
    let target_name = string(&args, "target")?;
    let path = string(&args, "path")?;
    let loaded = target::load_or_own(&target_name, &path)?;
    Ok(services::ir::routes(&loaded.document))
}

pub(crate) fn run(args: Map<String, Value>) -> CommandResult {
    let target_name = string(&args, "target")?;
    let args_line = optional_string(&args, "args")?;
    let path = string(&args, "path")?;
    services::process::run_native(&target_name, args_line.as_deref(), &path)?;
    Ok(Value::Null)
}

pub(crate) fn test(args: Map<String, Value>) -> CommandResult {
    let args_line = optional_string(&args, "args")?;
    services::process::run_tests(args_line.as_deref(), ".")?;
    Ok(Value::Null)
}

pub(crate) fn version() -> CommandResult {
    services::version()
}

pub(crate) fn echo(text: String, punctuation: String) -> CommandResult {
    services::echo(text, punctuation)
}

pub(crate) fn schema(tag: String) -> CommandResult {
    services::schema(tag)
}

pub(crate) fn failure(kind: String) -> CommandResult {
    adapters::failures::failure(kind)
}

pub(crate) fn declare(text: String, count: u32) -> CommandResult {
    services::declare(text, count)
}
