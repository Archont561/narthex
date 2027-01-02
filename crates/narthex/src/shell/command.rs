//! The commands of `<app> shell`, answered by the Rust host itself (task-94).
//!
//! The reference is `narthex/shell/commands.py`. The declarations here are
//! that module's, exactly: the same summaries, the same inputs, the same
//! dependencies on `get_shell` and `get_host`, and the same `module` and
//! `qualname` -- because the manifest a Rust app writes is compared with the
//! manifest a Python app writes, and a service group that reads differently is
//! a difference between the two faces.
//!
//! What differs is who answers. A Python binary crosses to
//! `narthex.shell.commands` and runs those functions; a Rust binary files its
//! own bodies under the same names (`.answered` and `.runs_session`), so the
//! declaration is no longer a promise with nothing behind it. The dependencies
//! resolve too: the native host answers the two service providers with
//! nothing, because there is no service object to inject when the code that
//! serves the group is already in the binary.

use std::collections::HashMap;
use std::path::{Path, PathBuf};

use narthex_core::failures::Failure;
use narthex_core::host::Host;
use narthex_core::serde_json::{Map, Value, json};

use super::kind::{Kind, readme};
use crate::app::Command;
use crate::{Depend, Param, arg};

/// The module the reference files the group's bodies under.
pub const MODULE: &str = "narthex.shell.commands";

/// The reference's name for `completion`, as the IR records it.
const COMPLETION: &str = "_completion_commands.<locals>.completion";
/// The reference's name for `completions`.
const COMPLETIONS: &str = "_completion_commands.<locals>.completions";
/// The reference's name for `install`.
const INSTALL: &str = "shell_group.<locals>.install";
/// The reference's name for `uninstall`.
const UNINSTALL: &str = "shell_group.<locals>.uninstall";
/// The reference's name for the session.
const REPL: &str = "shell_group.<locals>.repl";

/// The choices every `shell` input offers, in the reference's order.
const CHOICES: [&str; 4] = ["bash", "zsh", "fish", "powershell"];

/// The `get_shell` dependency the reference declares, kept for the manifest.
fn get_shell() -> Depend {
    Depend::new("get_shell", "narthex.shell.service", "get_shell")
        .returns("ShellPort", &["narthex.shell.ports.ShellPort"])
}

/// The `get_host` dependency the session declares, kept for the manifest.
fn get_host() -> Depend {
    Depend::new("get_host", "narthex.runtime.context", "get_host")
        .returns("Host", &["narthex.runtime.ports.Host"])
}

/// `completion <shell>`: print the script for one shell.
pub fn completion(app: String) -> Command {
    Command::new("completion")
        .summary("Print the completion script for a shell: bash, zsh, fish or powershell.")
        .returns("str", &[])
        .builtin()
        .context()
        .param(
            Param::argument("shell")
                .r#type("ShellKind")
                .choices(CHOICES),
        )
        .depend(get_shell())
        .located(MODULE, COMPLETION)
        .answered(move |_host, _plan, args| {
            let app = app.clone();
            Box::pin(async move {
                let raw = arg::<String>(&args, "shell")?;
                let kind = Kind::parse(&raw).map_err(Failure::usage)?;
                Ok::<Value, Failure>(Value::String(kind.script(&app)))
            })
        })
}

/// `completions <directory>`: write every shell's script and the README.
pub fn completions(app: String) -> Command {
    Command::new("completions")
        .summary("Write every shell's completion script and a README to a directory.")
        .description(
            "The README says where each shell loads its script from. ``shell\n\
             install <shell>`` writes one script there; this is for shipping them.",
        )
        .returns("dict[str, Any]", &[])
        .builtin()
        .context()
        .param(Param::argument("directory"))
        .depend(get_shell())
        .located(MODULE, COMPLETIONS)
        .answered(move |host, plan, args| {
            let app = app.clone();
            Box::pin(async move {
                let directory = arg::<String>(&args, "directory")?;
                let target = PathBuf::from(&directory);
                let env = host.environment();
                let home = home(&env);
                let mut files: Vec<(PathBuf, String)> = Kind::ALL
                    .iter()
                    .map(|kind| (target.join(kind.filename(&app)), kind.script(&app)))
                    .collect();
                files.push((target.join("README.md"), readme(&app, &env, &home)));
                for (path, text) in &files {
                    if let Some(Err(error)) =
                        plan.step(format!("write {}", path.display()), || write(path, text))
                    {
                        return Err(Failure::internal(error));
                    }
                }
                let written: Vec<String> = files
                    .iter()
                    .map(|(path, _)| path.display().to_string())
                    .collect();
                Ok(json!({ "directory": target.display().to_string(), "files": written }))
            })
        })
}

/// `install`: write the script where the shell loads it, then say what to do
/// with it.
pub fn install(app: String) -> Command {
    Command::new("install")
        .summary("Write the completion script where the shell will find it.")
        .returns("dict[str, Any]", &[])
        .builtin()
        .context()
        .param(shell_option())
        .param(
            Param::option("path")
                .r#type("str | None")
                .help("Where to write the script; the shell's own place by default"),
        )
        .param(
            Param::option("force")
                .r#type("bool")
                .default(false)
                .help("Overwrite an existing file"),
        )
        .depend(get_shell())
        .located(MODULE, INSTALL)
        .answered(move |host, plan, args| {
            let app = app.clone();
            Box::pin(async move {
                let env = host.environment();
                let kind = kind_of(&env, &args)?;
                let target = target(&env, kind, &app, &args)?;
                if target.exists() && !args.get("force").and_then(Value::as_bool).unwrap_or(false) {
                    let mut failure =
                        Failure::conflict(format!("{} already exists", target.display()));
                    failure.hint = Some("pass --force to overwrite it".to_string());
                    return Err(failure);
                }
                let text = kind.script(&app);
                if let Some(Err(error)) = plan.step(format!("write {}", target.display()), || {
                    write(&target, &text)
                }) {
                    return Err(Failure::internal(error));
                }
                if !plan.dry_run() {
                    for line in kind.next_steps(&target) {
                        say(host, &line);
                    }
                }
                Ok(json!({ "shell": kind.name(), "path": target.display().to_string() }))
            })
        })
}

/// `uninstall`: remove the script.
pub fn uninstall(app: String) -> Command {
    Command::new("uninstall")
        .summary("Remove the completion script.")
        .returns("dict[str, Any]", &[])
        .builtin()
        .context()
        .param(shell_option())
        .param(
            Param::option("path")
                .r#type("str | None")
                .help("Where the script is; the shell's own place by default"),
        )
        .depend(get_shell())
        .located(MODULE, UNINSTALL)
        .answered(move |host, plan, args| {
            let app = app.clone();
            Box::pin(async move {
                let env = host.environment();
                let kind = kind_of(&env, &args)?;
                let target = target(&env, kind, &app, &args)?;
                if !target.exists() {
                    return Err(Failure::not_found(format!(
                        "{} does not exist",
                        target.display()
                    )));
                }
                if let Some(Err(error)) = plan.step(format!("remove {}", target.display()), || {
                    std::fs::remove_file(&target).map_err(|error| error.to_string())
                }) {
                    return Err(Failure::internal(error));
                }
                Ok(json!({ "shell": kind.name(), "path": target.display().to_string() }))
            })
        })
}

/// The group's own command: the session, whose lines come from the host.
pub fn repl() -> Command {
    Command::new("shell")
        .summary("An interactive session, and the completion scripts for bash, zsh, fish and PowerShell.")
        .description(
            "With no sub-command this starts a session: one command line per line,\n\
             with the same parsing, prompts, hooks and output as on the command\n\
             line. TAB completes from the command tree; ``exit``, ``quit`` or\n\
             Ctrl-D leaves it; Ctrl-C drops the line being typed, or stops the\n\
             command that is running. Piped lines run as a script, without a\n\
             prompt.",
        )
        .builtin()
        .context()
        .depend(get_shell())
        .depend(get_host())
        .located(MODULE, REPL)
        .runs_session()
}

/// The four commands of the group, in the order the reference declares them.
pub(crate) fn commands(app: &str) -> Vec<Command> {
    vec![
        completion(app.to_string()),
        completions(app.to_string()),
        install(app.to_string()),
        uninstall(app.to_string()),
    ]
}

/// The `--shell` option both halves of install share.
fn shell_option() -> Param {
    Param::option("shell")
        .r#type("ShellKind")
        .choices(CHOICES)
        .help("bash, zsh, fish or powershell; $SHELL by default")
}

/// The shell a half of install runs for: the flag, else `$SHELL`.
fn kind_of(env: &HashMap<String, String>, args: &Map<String, Value>) -> Result<Kind, Failure> {
    match args.get("shell").and_then(Value::as_str) {
        Some(raw) => Kind::parse(raw).map_err(Failure::usage),
        None => match Kind::detect(env) {
            Ok(kind) => Ok(kind),
            Err(message) => {
                let mut failure = Failure::usage(message);
                failure.hint = Some(format!("pass --shell {}", Kind::names()));
                Err(failure)
            }
        },
    }
}

/// Where the script goes: `--path` under the run's directory, else the
/// place this shell loads it from.
fn target(
    env: &HashMap<String, String>,
    kind: Kind,
    app: &str,
    args: &Map<String, Value>,
) -> Result<PathBuf, Failure> {
    if let Some(path) = args.get("path").and_then(Value::as_str) {
        let cwd = std::env::current_dir().map_err(|error| Failure::internal(error.to_string()))?;
        return Ok(cwd.join(path));
    }
    Ok(kind.default_path(app, env, &home(env)))
}

/// Write one file, creating the directory it goes in: the reference's
/// `plan.step` body.
fn write(path: &Path, text: &str) -> Result<(), String> {
    if let Some(parent) = path.parent() {
        std::fs::create_dir_all(parent).map_err(|error| error.to_string())?;
    }
    std::fs::write(path, text).map_err(|error| error.to_string())
}

/// One line on the run's own stdout, where the reference's `ctx.console`
/// writes it.
fn say(host: &dyn Host, line: &str) {
    let out = host.stdout();
    out.write(format!("{line}\n").as_bytes());
    out.flush();
}

/// The home directory a shell's paths are built from: the run's `$HOME`,
/// else the process's, else the run's own directory -- the reference's
/// `ctx.env["HOME"] or Path.home()`.
fn home(env: &HashMap<String, String>) -> PathBuf {
    let named = |name: &str| {
        env.get(name)
            .filter(|value| !value.is_empty())
            .cloned()
            .or_else(|| std::env::var(name).ok().filter(|value| !value.is_empty()))
    };
    named("HOME")
        .or_else(|| named("USERPROFILE"))
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("."))
}
