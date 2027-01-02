use std::process::Command;

const BINARY: &str = env!("CARGO_BIN_EXE_cargo-narthex");

fn run(args: &[&str]) -> std::process::Output {
    Command::new(BINARY)
        .args(args)
        .output()
        .expect("run the cargo-narthex binary")
}

#[test]
fn the_version_command_runs_through_the_authoring_api() {
    let output = run(&["version"]);
    assert!(
        output.status.success(),
        "stderr: {}",
        String::from_utf8_lossy(&output.stderr)
    );
    let stdout = String::from_utf8(output.stdout).expect("version output is UTF-8");
    assert!(
        stdout.contains(env!("CARGO_PKG_VERSION")),
        "stdout did not contain the package version: {stdout:?}"
    );
}

#[test]
fn cargo_dispatcher_prefix_is_not_a_command() {
    let output = run(&["narthex", "version"]);
    assert!(
        output.status.success(),
        "stderr: {}",
        String::from_utf8_lossy(&output.stderr)
    );
    let stdout = String::from_utf8(output.stdout).expect("version output is UTF-8");
    assert!(
        stdout.contains(env!("CARGO_PKG_VERSION")),
        "stdout did not contain the package version: {stdout:?}"
    );
}

#[test]
fn help_declares_the_version_command() {
    let output = run(&["--help"]);
    assert!(
        output.status.success(),
        "stderr: {}",
        String::from_utf8_lossy(&output.stderr)
    );
    let stdout = String::from_utf8(output.stdout).expect("help output is UTF-8");
    assert!(
        stdout.contains("version"),
        "help omitted version: {stdout:?}"
    );
    assert!(
        stdout.contains("The installed version of narthex."),
        "help omitted the command summary: {stdout:?}"
    );
}

use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};

use narthex::serde_json::Value;

static NEXT_DIRECTORY: AtomicU64 = AtomicU64::new(0);

fn temporary_directory(label: &str) -> PathBuf {
    let sequence = NEXT_DIRECTORY.fetch_add(1, Ordering::Relaxed);
    let directory = std::env::temp_dir().join(format!(
        "narthex-tools-{label}-{}-{sequence}",
        std::process::id()
    ));
    std::fs::create_dir_all(&directory).expect("create a temporary project");
    directory
}

fn run_in(directory: &Path, args: &[&str]) -> std::process::Output {
    std::process::Command::new(BINARY)
        .args(args)
        .current_dir(directory)
        .output()
        .expect("run the cargo-narthex binary")
}

fn json_output(output: &std::process::Output) -> Value {
    narthex::serde_json::from_slice(&output.stdout).unwrap_or_else(|error| {
        panic!(
            "invalid JSON output: {error}: {}",
            String::from_utf8_lossy(&output.stdout)
        )
    })
}

fn write_native_ir(directory: &Path) -> PathBuf {
    let app = narthex::App::builder("demo")
        .help("A native demo.")
        .command(
            narthex::Command::new("hello")
                .summary("Say hello.")
                .param(
                    narthex::Param::option("name")
                        .default("world")
                        .help("Who to greet"),
                )
                .located("demo", "hello"),
        )
        .build();
    let manifest = directory.join("narthex.json");
    std::fs::write(&manifest, app.document().to_manifest()).expect("write native IR");
    manifest
}

#[test]
fn the_public_toolkit_has_the_python_command_names() {
    let output = run(&["--json", "commands"]);
    assert!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    let paths = json_output(&output);
    let names = paths
        .as_array()
        .expect("commands returns an array")
        .iter()
        .filter_map(Value::as_str)
        .filter_map(|path| path.strip_prefix("narthex "))
        .filter(|name| !name.contains(' ') && *name != "shell")
        .collect::<std::collections::BTreeSet<_>>();
    let expected = [
        "add", "check", "clients", "commands", "deps", "docs", "doctor", "explain", "ir",
        "manifest", "new", "routes", "run", "test", "version",
    ]
    .into_iter()
    .collect::<std::collections::BTreeSet<_>>();
    assert_eq!(names, expected);
}

#[test]
fn native_ir_drives_routes_manifest_docs_and_explain() {
    let directory = temporary_directory("ir");
    let manifest = write_native_ir(&directory);
    let target = manifest.to_str().expect("UTF-8 target");
    let path = directory.to_str().expect("UTF-8 path");

    let routes = run_in(
        &directory,
        &["--json", "routes", "--target", target, "--path", path],
    );
    assert!(
        routes.status.success(),
        "{}",
        String::from_utf8_lossy(&routes.stderr)
    );
    let routes = json_output(&routes);
    assert!(
        routes
            .as_array()
            .is_some_and(|items| items.iter().any(|route| {
                route["path"] == narthex::serde_json::json!(["demo", "hello"])
                    && route["flags"].as_array().is_some_and(|flags| {
                        flags.contains(&narthex::serde_json::json!("--name <name>"))
                    })
            }))
    );

    let explained = run_in(
        &directory,
        &[
            "--json", "explain", "--target", target, "--path", path, "--", "hello", "--name", "Ada",
        ],
    );
    assert!(
        explained.status.success(),
        "{}",
        String::from_utf8_lossy(&explained.stderr)
    );
    let explained = json_output(&explained);
    assert_eq!(explained["values"]["name"], "Ada");

    let docs = run_in(&directory, &["docs", "--target", target, "--path", path]);
    assert!(
        docs.status.success(),
        "{}",
        String::from_utf8_lossy(&docs.stderr)
    );
    assert!(String::from_utf8_lossy(&docs.stdout).contains("# demo"));

    let _ = std::fs::remove_dir_all(directory);
}

#[test]
fn a_failing_check_writes_its_report_and_exits_one() {
    let directory = temporary_directory("check");
    let manifest = write_native_ir(&directory);
    let mut document: Value =
        narthex::serde_json::from_str(&std::fs::read_to_string(&manifest).expect("read native IR"))
            .expect("parse native IR");
    document["commands"][0]["command"]["summary"] = Value::String(String::new());
    document["commands"][0]["command"]["params"][0]["help"] = Value::Null;
    let bad = directory.join("bad.json");
    std::fs::write(
        &bad,
        narthex::serde_json::to_string_pretty(&document).unwrap(),
    )
    .unwrap();
    std::fs::remove_file(&manifest).unwrap();

    let output = run_in(
        &directory,
        &[
            "--json",
            "check",
            "--target",
            bad.to_str().unwrap(),
            "--path",
            directory.to_str().unwrap(),
        ],
    );
    assert_eq!(
        output.status.code(),
        Some(1),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    let report = json_output(&output);
    assert_eq!(report["ok"], false);
    let rules = report["findings"]
        .as_array()
        .unwrap()
        .iter()
        .map(|finding| finding["rule"].as_str().unwrap())
        .collect::<std::collections::BTreeSet<_>>();
    assert!(rules.contains("docstring"));
    assert!(rules.contains("input-help"));
    let _ = std::fs::remove_dir_all(directory);
}

#[test]
fn scaffolding_add_and_clients_are_native_file_operations() {
    let directory = temporary_directory("files");
    let new = run_in(&directory, &["new", "demo-tool"]);
    assert!(
        new.status.success(),
        "{}",
        String::from_utf8_lossy(&new.stderr)
    );
    let project = directory.join("demo-tool");
    assert!(project.join("Cargo.toml").is_file());
    assert!(project.join("narthex.json").is_file());
    assert!(project.join("src/lib.rs").is_file());

    let dry = run_in(&directory, &["new", "dry-tool", "--dry-run"]);
    assert!(
        dry.status.success(),
        "{}",
        String::from_utf8_lossy(&dry.stderr)
    );
    assert!(!directory.join("dry-tool").exists());

    let add = run_in(&project, &["add", "users/search"]);
    assert!(
        add.status.success(),
        "{}",
        String::from_utf8_lossy(&add.stderr)
    );
    let command_module = project.join("src/commands/users/search.rs");
    assert!(command_module.is_file());
    assert!(
        std::fs::read_to_string(command_module)
            .unwrap()
            .contains("Hello, {name}!")
    );
    let registry = std::fs::read_to_string(project.join("src/commands/mod.rs")).unwrap();
    assert!(registry.contains("App::group(\"users\")"));
    assert!(registry.contains("users::search::command()"));
    let second = run_in(&project, &["add", "users/list"]);
    assert!(
        second.status.success(),
        "{}",
        String::from_utf8_lossy(&second.stderr)
    );
    let registry = std::fs::read_to_string(project.join("src/commands/mod.rs")).unwrap();
    assert!(
        registry.find("users::search::command()").unwrap()
            < registry.find("users::list::command()").unwrap()
    );
    let commands = run_in(&project, &["--json", "commands", "--path", "."]);
    assert!(
        commands.status.success(),
        "{}",
        String::from_utf8_lossy(&commands.stderr)
    );
    let paths = json_output(&commands);
    assert!(
        paths
            .as_array()
            .unwrap()
            .contains(&narthex::serde_json::json!("demo-tool users search"))
    );
    assert!(
        paths
            .as_array()
            .unwrap()
            .contains(&narthex::serde_json::json!("demo-tool users list"))
    );

    let clients = run_in(
        &project,
        &["clients", "--lang", "typescript", "--out", "generated"],
    );
    assert!(
        clients.status.success(),
        "{}",
        String::from_utf8_lossy(&clients.stderr)
    );
    let client = std::fs::read_to_string(project.join("generated/client.ts")).unwrap();
    assert!(client.contains("export class Client"));
    assert!(client.contains("Promise<string>"));

    let _ = std::fs::remove_dir_all(directory);
}

#[test]
fn scaffold_conflicts_and_dry_runs_are_safe() {
    let directory = temporary_directory("scaffold-safety");
    let new = run_in(&directory, &["new", "demo-tool"]);
    assert!(
        new.status.success(),
        "{}",
        String::from_utf8_lossy(&new.stderr)
    );
    let project = directory.join("demo-tool");

    let duplicate = run_in(&directory, &["new", "demo-tool"]);
    assert_eq!(duplicate.status.code(), Some(5));
    let dry_new = run_in(&directory, &["new", "dry-tool", "--dry-run"]);
    assert!(
        dry_new.status.success(),
        "{}",
        String::from_utf8_lossy(&dry_new.stderr)
    );
    assert!(!directory.join("dry-tool").exists());

    let add = run_in(&project, &["add", "users/search"]);
    assert!(
        add.status.success(),
        "{}",
        String::from_utf8_lossy(&add.stderr)
    );
    let duplicate_add = run_in(&project, &["add", "users/search"]);
    assert_eq!(duplicate_add.status.code(), Some(5));
    let dry_add = run_in(&project, &["add", "users/dry", "--dry-run"]);
    assert!(
        dry_add.status.success(),
        "{}",
        String::from_utf8_lossy(&dry_add.stderr)
    );
    assert!(!project.join("src/commands/users/dry.rs").exists());
    let forced = run_in(&project, &["add", "users/search", "--force"]);
    assert!(
        forced.status.success(),
        "{}",
        String::from_utf8_lossy(&forced.stderr)
    );
    let deep = run_in(&project, &["add", "admin/reports/daily"]);
    assert!(
        deep.status.success(),
        "{}",
        String::from_utf8_lossy(&deep.stderr)
    );
    assert!(
        project
            .join("src/commands/admin/reports/daily.rs")
            .is_file()
    );
    let _ = std::fs::remove_dir_all(directory);
}

#[test]
fn native_run_preserves_output_and_exit_status() {
    let success = run(&["run", BINARY, "--args", "version"]);
    assert!(
        success.status.success(),
        "{}",
        String::from_utf8_lossy(&success.stderr)
    );
    assert!(String::from_utf8_lossy(&success.stdout).contains(env!("CARGO_PKG_VERSION")));

    let failure = run(&["run", BINARY, "--args", "nope"]);
    assert_eq!(failure.status.code(), Some(2));
    assert!(String::from_utf8_lossy(&failure.stderr).contains("unknown command 'nope'"));
}

#[test]
fn manifest_check_detects_a_stale_stored_document() {
    let directory = temporary_directory("stale");
    let current = write_native_ir(&directory);
    let stored = directory.join("stored.json");
    let mut old: Value =
        narthex::serde_json::from_str(&std::fs::read_to_string(&current).unwrap()).unwrap();
    old["commands"][0]["command"]["summary"] = Value::String("Old".to_string());
    std::fs::write(
        &stored,
        narthex::serde_json::to_string_pretty(&old).unwrap(),
    )
    .unwrap();
    let stored_project = directory.join("stored-project");
    std::fs::create_dir(&stored_project).unwrap();
    std::fs::rename(&stored, stored_project.join("narthex.json")).unwrap();

    let output = run_in(
        &directory,
        &[
            "manifest",
            "--check",
            "--target",
            current.to_str().unwrap(),
            "--path",
            stored_project.to_str().unwrap(),
        ],
    );
    assert_eq!(output.status.code(), Some(5));
    assert!(String::from_utf8_lossy(&output.stderr).contains("the manifest is stale"));
    let _ = std::fs::remove_dir_all(directory);
}

/// AC#3 of TASK-97: a declaration's location reaches the surface a reader sees,
/// and the sentence it is reported in is the Python face's, byte for byte.
///
/// `conformance/tools/reference.json` is one document and `reference.md` is what
/// the Python reference renderer writes for it; the Rust `docs` command is held
/// to those bytes. The second half proves the location came from the
/// declaration rather than from the fixture: the same app built in process,
/// with `declared_at` naming its own source, renders that sentence too.
#[test]
fn the_reference_says_where_a_command_is_declared() {
    let root = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../..")
        .canonicalize()
        .expect("the repository root");
    let fixture = root.join("conformance/tools/reference.json");
    let output = run(&[
        "docs",
        "--target",
        fixture.to_str().expect("UTF-8 fixture"),
        "--path",
        root.to_str().expect("UTF-8 root"),
    ]);
    assert!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    let rendered = String::from_utf8(output.stdout).expect("the reference is UTF-8");
    let expected = std::fs::read_to_string(root.join("conformance/tools/reference.md"))
        .expect("the Python face's rendering");
    assert_eq!(rendered, expected, "the two faces' bytes");
    assert!(rendered.contains("Defined at `src/ledger.rs:12`."));

    let directory = temporary_directory("declared");
    let app = narthex::App::builder("hand")
        .command(
            narthex::Command::new("add")
                .summary("Add an entry.")
                .declared_at("src/hand.rs", 3)
                .located("hand", "add"),
        )
        .build();
    let manifest = directory.join("hand.json");
    std::fs::write(&manifest, app.document().to_manifest()).expect("write the document");
    let output = run(&[
        "docs",
        "--target",
        manifest.to_str().expect("UTF-8 manifest"),
        "--path",
        directory.to_str().expect("UTF-8 path"),
    ]);
    assert!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    let rendered = String::from_utf8(output.stdout).expect("the reference is UTF-8");
    assert!(
        rendered.contains("Defined at `src/hand.rs:3`."),
        "the declaration's own location, in the document and on the page: {rendered}"
    );
    let _ = std::fs::remove_dir_all(directory);
}

/// AC#5 of TASK-99: the `cargo narthex` page is the command set, measured
/// against the command set.
///
/// The page a Rust author reads (`docs/src/content/docs/reference/cargo-narthex.mdx`)
/// and the binary are two descriptions of one app. This test holds them to each
/// other in both directions: every command the binary declares has a heading on
/// the page and every heading names a command the binary has, each command's own
/// options appear on the page, and the exit-code table carries the statuses the
/// framework can answer with.
#[test]
fn the_page_documents_the_command_set_it_describes() {
    let root = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../..")
        .canonicalize()
        .expect("the repository root");
    let page =
        std::fs::read_to_string(root.join("docs/src/content/docs/reference/cargo-narthex.mdx"))
            .expect("the cargo narthex page");

    let listed = run(&["commands"]);
    assert!(
        listed.status.success(),
        "{}",
        String::from_utf8_lossy(&listed.stderr)
    );
    let paths: Vec<String> = String::from_utf8(listed.stdout)
        .expect("the command list is UTF-8")
        .lines()
        .map(|line| line.trim().trim_start_matches("narthex ").to_string())
        .filter(|path| !path.is_empty())
        .collect();
    assert_eq!(paths.len(), 20, "the toolkit's commands: {paths:?}");

    for path in &paths {
        // A top-level command gets a section of its own; the group's
        // sub-commands are rows in the group's table.
        let wanted = if path.contains(' ') {
            format!("`cargo narthex {path}")
        } else {
            // A top-level command's heading names its argument after the name.
            format!("### `cargo narthex {path}")
        };
        assert!(page.contains(&wanted), "the page omits {path}");

        let help = run(&[path.split(' ').next().expect("a command name"), "--help"]);
        let text = String::from_utf8_lossy(&help.stdout).to_string();
        for line in text.lines().filter(|line| line.starts_with("  -")) {
            let flags: Vec<&str> = line
                .split_whitespace()
                .filter(|word| word.starts_with('-'))
                .collect();
            for flag in flags {
                let flag = flag.trim_end_matches(',');
                // `--force, --no-force` spells the pair once on the page, and
                // the negative half is the positive half's other name.
                let named = page.contains(&format!("`{flag}`"))
                    || page.contains(flag)
                    || flag
                        .strip_prefix("--no-")
                        .is_some_and(|positive| page.contains(&format!("--{positive}")));
                assert!(named, "the page omits {flag} of {path}");
            }
        }
    }

    // Nothing on the page may name a command the binary does not have.
    for line in page.lines() {
        let Some(heading) = line.strip_prefix("### `cargo narthex ") else {
            continue;
        };
        let name = heading.split_whitespace().next().unwrap_or_default();
        let name = name.trim_end_matches('`');
        assert!(
            paths.iter().any(|path| path == name),
            "the page documents {name}, which the binary does not have"
        );
    }

    // The statuses the framework answers with, each in the table.
    for code in ["0", "1", "2", "3", "4", "5", "130", "141"] {
        assert!(
            page.contains(&format!("| {code} |")),
            "the exit-code table omits {code}"
        );
    }
}
