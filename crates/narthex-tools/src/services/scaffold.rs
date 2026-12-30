//! Rust project and command-module scaffolding.
//!
//! The generated project is a real `narthex` Rust application. Its initial
//! `narthex.json` is produced by the same builder declaration as `src/lib.rs`,
//! so the first inspection command has something native to read immediately.
//! `add` extends the same declaration in the generated command registry and
//! updates the stored IR; it never tries to parse or import Rust source.

use std::collections::{BTreeMap, BTreeSet};
use std::path::{Path, PathBuf};

use narthex::failures::Failure;
use narthex::ir::model::Document;
use narthex::ir::read_document;
use narthex::serde_json::{Value, json};
use narthex::{App, Command, IntoIr, Param};

const GENERATED_MARKER: &str = "// narthex:generated\n";
const REGISTRY: &str = "src/commands/mod.rs";
const MANIFEST: &str = "narthex.json";

/// A complete planned scaffold. File contents are deterministic and sorted by
/// relative path when the result is returned to the command line.
pub(crate) struct NewTool {
    pub name: String,
    pub package: String,
    pub root: PathBuf,
    pub files: BTreeMap<String, String>,
}

impl NewTool {
    pub fn existing(&self) -> Vec<String> {
        self.files
            .keys()
            .filter(|relative| self.root.join(relative).exists())
            .cloned()
            .collect()
    }

    pub fn file_names(&self) -> Vec<String> {
        self.files.keys().cloned().collect()
    }
}

/// Plan a new Cargo application without writing anything.
pub(crate) fn plan_new(
    name: &str,
    directory: Option<&str>,
    package: Option<&str>,
    cwd: &Path,
) -> Result<NewTool, Failure> {
    validate_project_name(name)?;
    let package = package.unwrap_or(name);
    let package = package.replace(['-', '.'], "_");
    validate_package_name(&package)?;
    let root = match directory {
        Some(directory) => {
            let directory = PathBuf::from(directory);
            if directory.is_absolute() {
                directory
            } else {
                cwd.join(directory)
            }
        }
        None => cwd.join(name),
    };
    let cargo_name = name;
    let manifest = format!(
        "[package]\nname = \"{cargo_name}\"\nversion = \"0.1.0\"\nedition = \"2024\"\n\n[dependencies]\nnarthex = \"0.2\"\n\n[lib]\nname = \"{package}\"\npath = \"src/lib.rs\"\n\n[[bin]]\nname = \"{cargo_name}\"\npath = \"src/main.rs\"\n\n# Keep this generated application independent of an enclosing workspace.\n[workspace]\n"
    );
    let library = format!(
        "//! The {cargo_name} command-line application.\n\npub mod commands;\n\nuse narthex::{{\n    App, Command, Param,\n}};\n\n/// Declare the application and its commands.\npub fn app() -> App {{\n    commands::register(\n        App::builder(\"{cargo_name}\")\n            .help(\"A native narthex command-line application.\")\n            .command(\n                Command::new(\"hello\")\n                    .summary(\"Say hello.\")\n                    .returns(\"str\", &[])\n                    .param(\n                        Param::option(\"name\")\n                            .r#type(\"str\")\n                            .default(\"world\")\n                            .help(\"Who to greet\"),\n                    )\n                    .handler(\"{package}\", \"hello\", |args| async move {{\n                        let name = narthex::arg::<String>(&args, \"name\")?;\n                        Ok(narthex::serde_json::Value::String(format!(\"Hello, {{name}}!\")))\n                    }}),\n            ),\n    )\n    .build()\n}}\n"
    );
    let main = format!(
        "use std::process::ExitCode;\n\nstruct {struct_name};\n\nimpl narthex::Application for {struct_name} {{\n    fn app() -> narthex::App {{\n        {package}::app()\n    }}\n}}\n\nfn main() -> ExitCode {{\n    narthex::run::<{struct_name}>()\n}}\n",
        struct_name = struct_name(&package)
    );
    let readme = format!(
        "# {cargo_name}\n\nA native [narthex](https://github.com/Archont561/narthex) command-line application.\n\n```console\ncargo run -- hello --name Ada\ncargo narthex manifest --path .\ncargo narthex routes --path .\ncargo narthex add users/search\n```\n\nThe initial `narthex.json` is the IR of the `hello` command. `add` writes a\ncommand module, registers it in `src/commands/mod.rs`, and refreshes the IR.\nAfter changing a declaration by hand, regenerate the manifest with your\napplication's IR writer before using `cargo narthex check`.\n"
    );
    let declaration = declaration(cargo_name, &package);
    let files = BTreeMap::from([
        (".gitignore".to_string(), "/target\n".to_string()),
        ("Cargo.toml".to_string(), manifest),
        ("README.md".to_string(), readme),
        (MANIFEST.to_string(), declaration.document().to_manifest()),
        (
            REGISTRY.to_string(),
            format!(
                "{GENERATED_MARKER}//! Command registry for {cargo_name}.\n\nuse narthex::Builder;\n\n/// Attach generated command modules to the root application.\npub fn register(builder: Builder) -> Builder {{\n    builder\n}}\n"
            ),
        ),
        ("src/lib.rs".to_string(), library),
        ("src/main.rs".to_string(), main),
    ]);
    Ok(NewTool {
        name: name.to_string(),
        package,
        root,
        files,
    })
}

/// Write a planned scaffold, refusing to replace an existing file unless the
/// caller explicitly asked for `--force`.
pub(crate) fn write_new(tool: &NewTool, force: bool) -> Result<usize, Failure> {
    if !force && let Some(existing) = tool.existing().first() {
        return Err(Failure::conflict(format!(
            "{} already exists",
            tool.root.join(existing).display()
        ))
        .with_hint("pass --force to overwrite it"));
    }
    let mut written = 0;
    for (relative, text) in &tool.files {
        let destination = tool.root.join(relative);
        if let Some(parent) = destination.parent() {
            std::fs::create_dir_all(parent).map_err(|error| {
                Failure::internal(format!("cannot create {}: {error}", parent.display()))
            })?;
        }
        std::fs::write(&destination, text).map_err(|error| {
            Failure::internal(format!("cannot write {}: {error}", destination.display()))
        })?;
        written += 1;
    }
    Ok(written)
}

/// Everything `add` will write. Paths are relative to `root`; the primary
/// path is the command module the user asked for.
pub(crate) struct AddPlan {
    pub root: PathBuf,
    pub files: BTreeMap<String, String>,
    pub primary: String,
}

impl AddPlan {
    pub fn destination(&self) -> PathBuf {
        self.root.join(&self.primary)
    }

    pub fn relative(&self) -> &str {
        &self.primary
    }
}

/// Plan one Rust command module, its registration, and its IR update.
///
/// A generated scaffold has a marked registry, which makes the ownership
/// boundary explicit. For another Rust project, `add` refuses to rewrite an
/// unfamiliar registry instead of guessing at its composition root.
pub(crate) fn plan_add(
    path: &str,
    root: &Path,
    package: Option<&str>,
    force: bool,
) -> Result<AddPlan, Failure> {
    let segments = command_segments(path)?;
    let package = package
        .map(str::to_string)
        .or_else(|| cargo_package_name(&root.join("Cargo.toml")))
        .ok_or_else(|| {
            Failure::not_found(format!(
                "no Rust package found under {}",
                root.join("Cargo.toml").display()
            ))
            .with_hint("pass --package to name the crate")
        })?
        .replace(['-', '.'], "_");
    validate_package_name(&package)?;

    let registry_path = root.join(REGISTRY);
    let registry_text = std::fs::read_to_string(&registry_path).map_err(|_error| {
        Failure::not_found(format!(
            "no generated command registry at {}",
            registry_path.display()
        ))
        .with_hint("create the project with cargo narthex new, or register the module yourself")
    })?;
    if !registry_text.starts_with(GENERATED_MARKER) && !force {
        return Err(Failure::conflict(format!(
            "{} is not a generated command registry",
            registry_path.display()
        ))
        .with_hint("register the new module in your composition root yourself"));
    }

    let manifest_path = root.join(MANIFEST);
    let manifest_text = std::fs::read_to_string(&manifest_path).map_err(|_error| {
        Failure::not_found(format!("no native IR found at {}", manifest_path.display()))
            .with_hint("run cargo narthex manifest to write the project IR first")
    })?;
    let document = read_document(&manifest_text).map_err(|error| {
        Failure::internal(format!(
            "cannot read native IR {}: {error}",
            manifest_path.display()
        ))
    })?;
    let mut value = document.to_value();
    let module_segments = segments
        .iter()
        .map(|segment| module_segment(segment))
        .collect::<Vec<_>>();
    let module = format!("{}::commands::{}", package, module_segments.join("::"));
    let descriptor = generated_command(&segments, &module).into_ir();
    insert_command(&mut value, &segments, descriptor, force, &module)?;
    let updated = read_document(&value.to_string())
        .map_err(|error| Failure::internal(format!("cannot update native IR: {error}")))?;

    let registry = registry_source(&updated, &package)?;
    let mut files = BTreeMap::new();
    files.insert(MANIFEST.to_string(), updated.to_manifest());
    files.insert(REGISTRY.to_string(), registry);

    // Generate the module tree for every generated command, while leaving
    // existing leaf files untouched unless this invocation explicitly replaces
    // the requested one.
    let registrations = generated_registrations(&updated, &package)?;
    let mut tree = RegistryTree::default();
    for registration in registrations {
        tree.insert(&registration)?;
    }
    let primary = format!("src/commands/{}.rs", module_segments.join("/"));
    files.insert(
        primary.clone(),
        generated_source(&segments, &package, &module),
    );
    tree.write_module_files(root, &mut files)?;

    // Preflight user-owned files before returning a plan. Generated registry
    // and module files may be refreshed; an unfamiliar leaf is protected.
    for (relative, text) in &files {
        let destination = root.join(relative);
        if !destination.exists() {
            continue;
        }
        if destination.is_dir() {
            return Err(Failure::conflict(format!(
                "{} is a directory",
                destination.display()
            )));
        }
        let generated = relative == MANIFEST
            || relative == REGISTRY
            || relative.ends_with("/mod.rs")
            || relative == &primary;
        if !generated && !force {
            return Err(
                Failure::conflict(format!("{} already exists", destination.display()))
                    .with_hint("pass --force to overwrite it"),
            );
        }
        if (relative == REGISTRY || relative.ends_with("/mod.rs"))
            && !text.starts_with(GENERATED_MARKER)
            && !force
        {
            return Err(Failure::conflict(format!(
                "{} is not a generated command registry",
                destination.display()
            )));
        }
        if relative == &primary && destination.exists() && !force {
            return Err(
                Failure::conflict(format!("{} already exists", destination.display()))
                    .with_hint("pass --force to overwrite it"),
            );
        }
    }

    Ok(AddPlan {
        root: root.to_path_buf(),
        files,
        primary,
    })
}

/// Write one planned command, its generated registry files, and its IR.
pub(crate) fn write_add(plan: &AddPlan, force: bool) -> Result<Vec<PathBuf>, Failure> {
    if plan.destination().exists() && !force {
        return Err(
            Failure::conflict(format!("{} already exists", plan.destination().display()))
                .with_hint("pass --force to overwrite it"),
        );
    }
    let mut written = Vec::new();
    for (relative, text) in &plan.files {
        let destination = plan.root.join(relative);
        if destination.is_dir() {
            return Err(Failure::conflict(format!(
                "{} is a directory",
                destination.display()
            )));
        }
        if let Some(parent) = destination.parent() {
            std::fs::create_dir_all(parent).map_err(|error| {
                Failure::internal(format!("cannot create {}: {error}", parent.display()))
            })?;
        }
        std::fs::write(&destination, text).map_err(|error| {
            Failure::internal(format!("cannot write {}: {error}", destination.display()))
        })?;
        written.push(destination);
    }
    Ok(written)
}

fn command_segments(path: &str) -> Result<Vec<String>, Failure> {
    let segments = path.split('/').map(str::trim).collect::<Vec<_>>();
    if segments.is_empty()
        || segments.iter().any(|segment| {
            segment.is_empty()
                || *segment == "."
                || *segment == ".."
                || !segment
                    .chars()
                    .next()
                    .is_some_and(|first| first.is_alphanumeric())
                || !segment.chars().all(|character| {
                    character.is_alphanumeric()
                        || character == '_'
                        || character == '-'
                        || character == '.'
                })
        })
    {
        return Err(Failure::internal(format!("'{path}' is not a command path"))
            .with_hint("use words such as users/search"));
    }
    Ok(segments.into_iter().map(str::to_string).collect())
}

fn generated_command(segments: &[String], module: &str) -> Command {
    let leaf = segments.last().expect("a command path has a leaf");
    Command::new(leaf.clone())
        .summary(format!("The {leaf} command."))
        .returns("str", &[])
        .param(
            Param::option("name")
                .r#type("str")
                .default("world")
                .help("Who to greet"),
        )
        .located(module, "command")
}

fn generated_source(segments: &[String], package: &str, module: &str) -> String {
    let leaf = segments.last().expect("a command path has a leaf");
    let _ = package; // The module already contains the crate's public name.
    format!(
        "//! The `{path}` command.\n\nuse narthex::{{Command, Param}};\n\n/// Declare the `{path}` command.\npub fn command() -> Command {{\n    Command::new(\"{leaf}\")\n        .summary(\"The {leaf} command.\")\n        .returns(\"str\", &[])\n        .param(\n            Param::option(\"name\")\n                .r#type(\"str\")\n                .default(\"world\")\n                .help(\"Who to greet\"),\n        )\n        .handler(\"{module}\", \"command\", |args| async move {{\n            let name = narthex::arg::<String>(&args, \"name\")?;\n            Ok(narthex::serde_json::Value::String(format!(\"Hello, {{name}}!\")))\n        }})\n}}\n",
        path = segments.join("/")
    )
}

fn insert_command(
    node: &mut Value,
    path: &[String],
    descriptor: Value,
    replace: bool,
    module: &str,
) -> Result<(), Failure> {
    let leaf = path.first().expect("a command path has a leaf");
    let existing = {
        let commands = node
            .get_mut("commands")
            .and_then(Value::as_array_mut)
            .ok_or_else(|| Failure::internal("the native IR node has no command list"))?;
        commands.iter().position(|mount| mount["name"] == *leaf)
    };
    if let Some(index) = existing {
        let generated = node["commands"][index]["command"]["module"]
            .as_str()
            .is_some_and(|found| found.starts_with(module));
        if !generated || !replace {
            return Err(duplicate_command(leaf));
        }
        node["commands"][index]["command"] = descriptor;
        return Ok(());
    }
    let app_index = {
        let apps = node
            .get_mut("apps")
            .and_then(Value::as_array_mut)
            .ok_or_else(|| Failure::internal("the native IR node has no app list"))?;
        apps.iter().position(|app| app["name"] == *leaf)
    };
    if let Some(index) = app_index {
        if path.len() == 1 {
            if !replace {
                return Err(duplicate_command(leaf));
            }
            node["apps"]
                .as_array_mut()
                .expect("the app list was present")
                .remove(index);
        } else {
            return insert_command(
                &mut node["apps"][index],
                &path[1..],
                descriptor,
                replace,
                module,
            );
        }
    }
    if path.len() == 1 {
        node["commands"]
            .as_array_mut()
            .expect("the command list was present")
            .push(json!({
                "kind": "command",
                "name": leaf,
                "command": descriptor,
            }));
        return Ok(());
    }
    if node["apps"]
        .as_array()
        .is_some_and(|apps| apps.iter().any(|app| app["name"] == *leaf))
    {
        return Err(duplicate_command(leaf));
    }
    let mut group = json!({
        "kind": "group",
        "name": leaf,
        "help": format!("The {leaf} command group."),
        "mcp": false,
        "hooks": [],
        "renderers": [],
        "command": null,
        "commands": [],
        "apps": [],
        "problems": [],
    });
    insert_command(&mut group, &path[1..], descriptor, replace, module)?;
    let apps = node["apps"]
        .as_array_mut()
        .expect("the app list was present");
    // Builder::build appends the built-in shell after the author's groups.
    // Keep a stored root manifest in that same order.
    let insertion = apps
        .iter()
        .position(|app| app["name"] == "shell")
        .unwrap_or(apps.len());
    apps.insert(insertion, group);
    Ok(())
}

fn duplicate_command(name: &str) -> Failure {
    Failure::conflict(format!("the command '{name}' is already registered"))
        .with_hint("choose another path or pass --force to replace a generated command")
}

#[derive(Default)]
struct RegistryTree {
    // IR declaration order is significant. Do not sort these vectors: the
    // generated application and the stored manifest must walk them identically.
    commands: Vec<(String, String)>,
    groups: Vec<(String, RegistryTree)>,
}

struct Registration {
    path: Vec<String>,
    module: String,
}

impl RegistryTree {
    fn insert(&mut self, registration: &Registration) -> Result<(), Failure> {
        let Some((leaf, groups)) = registration.path.split_last() else {
            return Ok(());
        };
        let mut node = self;
        for group in groups {
            if node.commands.iter().any(|(name, _)| name == group) {
                return Err(Failure::conflict(format!(
                    "the command '{group}' conflicts with a command group"
                )));
            }
            let index = match node.groups.iter().position(|(name, _)| name == group) {
                Some(index) => index,
                None => {
                    node.groups.push((group.clone(), RegistryTree::default()));
                    node.groups.len() - 1
                }
            };
            node = &mut node.groups[index].1;
        }
        if node.groups.iter().any(|(name, _)| name == leaf) {
            return Err(Failure::conflict(format!(
                "the command '{leaf}' conflicts with a command group"
            )));
        }
        if let Some((_, module)) = node.commands.iter_mut().find(|(name, _)| name == leaf) {
            *module = registration.module.clone();
            return Err(duplicate_command(leaf));
        }
        node.commands
            .push((leaf.clone(), registration.module.clone()));
        Ok(())
    }

    fn write_module_files(
        &self,
        root: &Path,
        files: &mut BTreeMap<String, String>,
    ) -> Result<(), Failure> {
        self.write_module_files_at(root, Path::new("src/commands"), files)
    }

    fn write_module_files_at(
        &self,
        root: &Path,
        directory: &Path,
        files: &mut BTreeMap<String, String>,
    ) -> Result<(), Failure> {
        for (name, _) in &self.commands {
            let relative = directory.join(format!("{}.rs", module_segment(name)));
            let relative = relative.to_string_lossy().replace('\\', "/");
            // The requested leaf is written by the caller. Other leaves are
            // already present and must not be overwritten by a registry refresh.
            if !files.contains_key(&relative) && !root.join(&relative).is_file() {
                return Err(Failure::conflict(format!(
                    "the registered command module {} is missing",
                    root.join(&relative).display()
                )));
            }
        }
        for (name, group) in &self.groups {
            let group_directory = directory.join(module_segment(name));
            let relative = group_directory.join("mod.rs");
            let relative = relative.to_string_lossy().replace('\\', "/");
            let mut text = format!("{GENERATED_MARKER}//! Command modules for {name}.\n\n");
            text.push_str(&group.declarations());
            files.insert(relative, text);
            group.write_module_files_at(root, &group_directory, files)?;
        }
        Ok(())
    }

    fn declarations(&self) -> String {
        let mut text = String::new();
        for (name, _) in &self.commands {
            text.push_str(&format!("pub mod {};\n", module_segment(name)));
        }
        for (name, _) in &self.groups {
            text.push_str(&format!("pub mod {};\n", module_segment(name)));
        }
        text
    }

    fn register_expression(&self, path: &[String]) -> String {
        let mut expression = String::new();
        for (name, _) in &self.commands {
            expression.push_str(&format!(
                ".command(crate::commands::{}::command())",
                module_path(path, name)
            ));
        }
        for (name, group) in &self.groups {
            let mut child_path = path.to_vec();
            child_path.push(name.clone());
            expression.push_str(&format!(
                ".include(narthex::App::group(\"{}\").help(\"The {name} command group.\"){})",
                name,
                group.register_expression(&child_path)
            ));
        }
        expression
    }
}

fn registry_source(document: &Document, package: &str) -> Result<String, Failure> {
    let registrations = generated_registrations(document, package)?;
    let mut tree = RegistryTree::default();
    for registration in registrations {
        tree.insert(&registration)?;
    }
    let declarations = tree.declarations();
    let body = tree.register_expression(&[]);
    Ok(format!(
        "{GENERATED_MARKER}//! Command registry for {package}.\n\nuse narthex::Builder;\n\n{declarations}\n/// Attach generated command modules to the root application.\npub fn register(builder: Builder) -> Builder {{\n    builder{body}\n}}\n"
    ))
}

fn generated_registrations(
    document: &Document,
    package: &str,
) -> Result<Vec<Registration>, Failure> {
    let prefix = format!("{package}::commands");
    let mut registrations = Vec::new();
    for entry in super::ir::commands(document) {
        let Some(module) = entry.descriptor.module.clone() else {
            continue;
        };
        if !module.starts_with(&format!("{prefix}::")) {
            continue;
        }
        if entry.path.len() < 2 {
            continue;
        }
        registrations.push(Registration {
            path: entry.path.into_iter().skip(1).collect(),
            module,
        });
    }
    let mut seen = BTreeSet::new();
    for registration in &registrations {
        if !seen.insert(registration.path.clone()) {
            return Err(duplicate_command(&registration.path.join("/")));
        }
    }
    Ok(registrations)
}

fn module_path(path: &[String], leaf: &str) -> String {
    path.iter()
        .map(|segment| module_segment(segment))
        .chain(std::iter::once(module_segment(leaf)))
        .collect::<Vec<_>>()
        .join("::")
}

fn module_segment(segment: &str) -> String {
    let normalized = segment.replace(['-', '.'], "_");
    let mut chars = normalized.chars();
    let valid_start = chars
        .next()
        .is_some_and(|first| first.is_alphabetic() || first == '_');
    if valid_start && !is_keyword(&normalized) {
        normalized
    } else {
        format!("_{normalized}")
    }
}

fn is_keyword(segment: &str) -> bool {
    [
        "as", "async", "await", "break", "const", "continue", "crate", "dyn", "else", "enum",
        "extern", "false", "fn", "for", "if", "impl", "in", "let", "loop", "match", "mod", "move",
        "mut", "pub", "ref", "return", "self", "Self", "static", "struct", "super", "trait",
        "true", "type", "unsafe", "use", "where", "while", "union",
    ]
    .contains(&segment)
}

fn declaration(name: &str, package: &str) -> App {
    App::builder(name)
        .help("A native narthex command-line application.")
        .command(
            Command::new("hello")
                .summary("Say hello.")
                .returns("str", &[])
                .param(
                    Param::option("name")
                        .r#type("str")
                        .default("world")
                        .help("Who to greet"),
                )
                .located(package, "hello"),
        )
        .build()
}

fn validate_project_name(name: &str) -> Result<(), Failure> {
    let mut chars = name.chars();
    let valid = chars.next().is_some_and(|first| first.is_alphanumeric())
        && name
            .chars()
            .all(|character| character.is_alphanumeric() || character == '_' || character == '-')
        && !name.chars().any(char::is_whitespace);
    if valid {
        Ok(())
    } else {
        Err(Failure::usage(format!(
            "'{name}' is not a valid command name"
        )))
    }
}

fn validate_package_name(name: &str) -> Result<(), Failure> {
    let mut chars = name.chars();
    if chars
        .next()
        .is_some_and(|first| first.is_alphabetic() || first == '_')
        && name
            .chars()
            .all(|character| character.is_alphanumeric() || character == '_')
    {
        Ok(())
    } else {
        Err(Failure::usage(format!(
            "'{name}' is not a valid Rust crate name"
        )))
    }
}

fn struct_name(package: &str) -> String {
    let mut upper = String::new();
    let mut capitalize = true;
    for character in package.chars() {
        if character == '_' {
            capitalize = true;
        } else if capitalize {
            upper.extend(character.to_uppercase());
            capitalize = false;
        } else {
            upper.push(character);
        }
    }
    if upper.is_empty() {
        "App".to_string()
    } else {
        upper
    }
}

fn cargo_package_name(manifest: &Path) -> Option<String> {
    let text = std::fs::read_to_string(manifest).ok()?;
    let mut in_package = false;
    for line in text.lines() {
        let line = line.trim();
        if line.starts_with('[') {
            in_package = line == "[package]";
        } else if in_package
            && let Some((key, value)) = line.split_once('=')
            && key.trim() == "name"
        {
            return value
                .trim()
                .strip_prefix('"')
                .and_then(|value| value.strip_suffix('"'))
                .map(str::to_string);
        }
    }
    None
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_scaffold_contains_a_native_app_and_matching_ir() {
        let root = std::env::temp_dir().join(format!("narthex-scaffold-{}", std::process::id()));
        let tool = plan_new("demo-tool", None, None, &root).expect("the scaffold plans");
        assert!(tool.files.contains_key("Cargo.toml"));
        assert!(tool.files.contains_key("narthex.json"));
        assert!(tool.files["narthex.json"].contains("\"hello\""));
        assert!(tool.files["src/lib.rs"].contains("Hello, {name}!"));
        assert!(tool.files[REGISTRY].contains("pub fn register"));
        assert!(!tool.root.exists() || tool.existing().is_empty());
        let _ = std::fs::remove_dir_all(root);
    }

    #[test]
    fn command_paths_cannot_escape_the_project() {
        assert!(command_segments("../outside").is_err());
        assert!(command_segments("not a path").is_err());
        assert_eq!(
            command_segments("users/search").unwrap(),
            vec!["users", "search"]
        );
    }

    #[test]
    fn nested_commands_become_groups_in_the_ir() {
        let root = std::env::temp_dir().join(format!("narthex-add-{}", std::process::id()));
        let tool = plan_new("demo-tool", None, None, &root).unwrap();
        write_new(&tool, false).unwrap();
        let plan = plan_add("users/search", &tool.root, None, false).unwrap();
        write_add(&plan, false).unwrap();
        let document =
            read_document(&std::fs::read_to_string(tool.root.join(MANIFEST)).unwrap()).unwrap();
        let routes = super::super::ir::routes(&document);
        assert!(routes.as_array().is_some_and(|routes| {
            routes
                .iter()
                .any(|route| route["path"] == json!(["demo-tool", "users", "search"]))
        }));

        let plan = plan_add("admin/reports/daily", &tool.root, None, false).unwrap();
        write_add(&plan, false).unwrap();
        let document =
            read_document(&std::fs::read_to_string(tool.root.join(MANIFEST)).unwrap()).unwrap();
        let value = document.to_value();
        let admin = value["apps"]
            .as_array()
            .unwrap()
            .iter()
            .find(|app| app["name"] == "admin")
            .unwrap();
        assert!(
            admin["apps"]
                .as_array()
                .unwrap()
                .iter()
                .any(|app| app["name"] == "reports")
        );
        assert!(
            !admin["apps"]
                .as_array()
                .unwrap()
                .iter()
                .any(|app| app["name"] == "shell")
        );
        let routes = super::super::ir::routes(&document);
        assert!(routes.as_array().is_some_and(|routes| {
            routes
                .iter()
                .any(|route| route["path"] == json!(["demo-tool", "admin", "reports", "daily"]))
        }));
        let _ = std::fs::remove_dir_all(root);
    }
}
