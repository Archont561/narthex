//! Settings for Rust authors (task-95): the typed model and `<app> config`.
//!
//! The reference is `packages/narthex/src/narthex/settings/`. What it declares
//! is `narthex.settings.commands`: five commands -- `path`, `list`, `get`,
//! `set` and `init` -- filed under `config_group.<locals>.*`, mounted as an app
//! called `config` on every root that declares a settings model, and never
//! exposed to agents. The declarations here are that module's exactly, because
//! a Rust app's manifest is compared with a Python app's.
//!
//! What differs is who answers: a Python binary runs those functions, and a
//! Rust binary files its own bodies under the same names (task-94's rule for
//! the `shell` group). The bodies read the model from the app, the layers from
//! the host -- its environment, its working directory and the run's `--set`
//! map -- and the engine in [`narthex_core::settings`] does the merging, so the
//! two faces agree on the winner and on every refusal.
//!
//! `Settings` is the model: [`Settings::new`](crate::settings::Settings::new)
//! names it, [`format`](crate::settings::Settings::format) and
//! [`global_path`](crate::settings::Settings::global_path) say where the files
//! are, and [`setting`](crate::settings::Settings::setting) declares one typed
//! setting at a time. The `#[settings]` macro in `narthex-macros` writes the
//! same chain from a struct.

use std::path::PathBuf;

use narthex_core::failures::Failure;
use narthex_core::host::Host;
use narthex_core::serde_json::{Map, Value, json};

pub use narthex_core::settings::{MASK, Merged, SUPPORTED, Setting, Settings};

use crate::app::{App, Builder, Command};
use crate::{Depend, Param, arg};

/// The module the reference files the group's bodies under.
pub const MODULE: &str = "narthex.settings.commands";

/// The reference's name for `path`, as the IR records it.
const SHOW_PATH: &str = "config_group.<locals>.show_path";
/// The reference's name for `list`.
const LIST_SETTINGS: &str = "config_group.<locals>.list_settings";
/// The reference's name for `get`.
const GET_SETTING: &str = "config_group.<locals>.get_setting";
/// The reference's name for `set`.
const SET_SETTING: &str = "config_group.<locals>.set_setting";
/// The reference's name for `init`.
const INIT_FILE: &str = "config_group.<locals>.init_file";

/// The help of the group, as the reference words it.
const CONFIG_HELP: &str = "Read and write the settings files.";

/// The two scopes a write takes, in the reference's order.
const SCOPES: [&str; 2] = ["local", "global"];

/// The `get_settings` dependency the reference declares, kept for the manifest.
fn get_settings() -> Depend {
    Depend::new("get_settings", "narthex.settings", "get_settings").returns("Settings[Any]", &[])
}

/// The file a write goes to: the global one, or the discovered local one and,
/// when there is none, the file beside the working directory.
fn target(
    settings: &Settings,
    host: &dyn Host,
    app: &str,
    scope: &str,
) -> Result<PathBuf, Failure> {
    let cwd = working(host);
    if scope == "global" {
        return match settings.global_path.as_ref() {
            Some(path) => Ok(path.clone()),
            None => Err(Failure::usage("this app has no global config file")
                .with_hint("pass --scope local")),
        };
    }
    Ok(settings
        .discover(&cwd, app)?
        .unwrap_or_else(|| cwd.join(format!("{app}.{}", settings.suffix()))))
}

/// The directory a run is about: the host's, or this process's when the host
/// carries none.
fn working(host: &dyn Host) -> PathBuf {
    host.working_directory()
        .unwrap_or_else(|| std::env::current_dir().unwrap_or_else(|_| PathBuf::from(".")))
}

/// The merged model, as every command that reads values asks for it.
fn merged(settings: &Settings, host: &dyn Host, app: &str) -> Result<Merged, Failure> {
    settings.merge(app, &host.environment(), &working(host), &host.overrides())
}

/// An option of the command, read the way the builder declared it.
fn option(args: &Map<String, Value>, name: &str) -> Value {
    args.get(name).cloned().unwrap_or(Value::Null)
}

/// `config path`: show which config files are in use.
pub fn path(app: String, settings: Settings) -> Command {
    Command::new("path")
        .summary("Show which config files are in use.")
        .returns("dict[str, Any]", &[])
        .builtin()
        .context()
        .depend(get_settings())
        .located(MODULE, SHOW_PATH)
        .answered(move |host, _plan, _args| {
            let app = app.clone();
            let settings = settings.clone();
            Box::pin(async move {
                let local = settings.discover(&working(host), &app)?;
                Ok::<Value, Failure>(json!({
                    "format": settings.format,
                    "global": settings
                        .global_path
                        .as_ref()
                        .map(|path| path.display().to_string()),
                    "local": local.map(|path| path.display().to_string()),
                }))
            })
        })
}

/// `config list`: list every setting with its value and where it comes from.
pub fn list(app: String, settings: Settings) -> Command {
    Command::new("list")
        .summary("List every setting with its value and where it comes from.")
        .returns("list[dict[str, Any]]", &[])
        .builtin()
        .context()
        .param(
            Param::field("reveal")
                .r#type("bool")
                .required(false)
                .default(json!(false))
                .help("Show secret values"),
        )
        .depend(get_settings())
        .located(MODULE, LIST_SETTINGS)
        .answered(move |host, _plan, args| {
            let app = app.clone();
            let settings = settings.clone();
            Box::pin(async move {
                let reveal = option(&args, "reveal").as_bool().unwrap_or(false);
                let found = merged(&settings, host, &app)?;
                let mut rows = Vec::with_capacity(settings.fields.len());
                for field in &settings.fields {
                    let value = found.get(&field.name).cloned().unwrap_or(Value::Null);
                    rows.push(json!({
                        "key": field.name,
                        "value": settings.mask(field, &value, reveal),
                        "source": found.sources.get(&field.name).cloned().unwrap_or(Value::Null),
                    }));
                }
                Ok::<Value, Failure>(Value::Array(rows))
            })
        })
}

/// `config get <key>`: print one setting.
pub fn get(app: String, settings: Settings) -> Command {
    Command::new("get")
        .summary("Print one setting.")
        .returns("Any", &[])
        .builtin()
        .context()
        .param(Param::argument("key").r#type("str"))
        .param(
            Param::field("reveal")
                .r#type("bool")
                .required(false)
                .default(json!(false))
                .help("Show a secret value"),
        )
        .depend(get_settings())
        .located(MODULE, GET_SETTING)
        .answered(move |host, _plan, args| {
            let app = app.clone();
            let settings = settings.clone();
            Box::pin(async move {
                let key: String = arg(&args, "key")?;
                let reveal = option(&args, "reveal").as_bool().unwrap_or(false);
                let field = settings.field(&key)?;
                let found = merged(&settings, host, &app)?;
                let value = found.get(&key).cloned().unwrap_or(Value::Null);
                Ok::<Value, Failure>(settings.mask(field, &value, reveal))
            })
        })
}

/// `config set KEY=VALUE`: set one setting in a config file.
pub fn set(app: String, settings: Settings) -> Command {
    Command::new("set")
        .summary("Set one setting in a config file.")
        .returns("dict[str, Any]", &[])
        .builtin()
        .context()
        .param(Param::argument("assignment").r#type("str"))
        .param(
            Param::field("scope")
                .r#type("Literal['local', 'global']")
                .required(false)
                .choices(SCOPES)
                .default(json!("local"))
                .help("Which file to write"),
        )
        .depend(get_settings())
        .located(MODULE, SET_SETTING)
        .answered(move |host, plan, args| {
            let app = app.clone();
            let settings = settings.clone();
            Box::pin(async move {
                let assignment: String = arg(&args, "assignment")?;
                let scope = option(&args, "scope")
                    .as_str()
                    .unwrap_or("local")
                    .to_string();
                let Some((key, raw)) = assignment.split_once('=') else {
                    return Err(Failure::usage(format!(
                        "expected KEY=VALUE, not '{assignment}'"
                    )));
                };
                if key.is_empty() {
                    return Err(Failure::usage(format!(
                        "expected KEY=VALUE, not '{assignment}'"
                    )));
                }
                let field = settings.field(key)?;
                let target = target(&settings, host, &app, &scope)?;
                let mut data = if target.is_file() {
                    settings.read(&target)?
                } else {
                    Map::new()
                };
                let value = settings.from_text(field, raw, key)?;
                data.insert(key.to_string(), value.clone());
                // The file keeps the model's order, and only what it already
                // held or what this assignment added.
                let mut written = Map::new();
                for field in &settings.fields {
                    if let Some(value) = data.get(&field.name) {
                        written.insert(field.name.clone(), value.clone());
                    }
                }
                let path = target.clone();
                let settings_for_write = settings.clone();
                plan.step(format!("set {key} in {}", path.display()), move || {
                    settings_for_write.write(&path, &written)
                })
                .transpose()?;
                Ok::<Value, Failure>(json!({
                    "key": key,
                    "value": settings.mask(field, &value, false),
                    "file": target.display().to_string(),
                }))
            })
        })
}

/// `config init`: write a config file with the current values; secrets are left
/// empty.
pub fn init(app: String, settings: Settings) -> Command {
    Command::new("init")
        .summary("Write a config file with the current values; secrets are left empty.")
        .returns("dict[str, Any]", &[])
        .builtin()
        .context()
        .param(
            Param::field("scope")
                .r#type("Literal['local', 'global']")
                .required(false)
                .choices(SCOPES)
                .default(json!("local"))
                .help("Which file to create"),
        )
        .param(
            Param::field("force")
                .r#type("bool")
                .required(false)
                .default(json!(false))
                .help("Overwrite an existing file"),
        )
        .depend(get_settings())
        .located(MODULE, INIT_FILE)
        .answered(move |host, plan, args| {
            let app = app.clone();
            let settings = settings.clone();
            Box::pin(async move {
                let scope = option(&args, "scope")
                    .as_str()
                    .unwrap_or("local")
                    .to_string();
                let force = option(&args, "force").as_bool().unwrap_or(false);
                let target = target(&settings, host, &app, &scope)?;
                if target.exists() && !force {
                    return Err(
                        Failure::conflict(format!("{} already exists", target.display()))
                            .with_hint("pass --force to overwrite it"),
                    );
                }
                let found = merged(&settings, host, &app)?;
                let mut written = Map::new();
                for field in &settings.fields {
                    let value = found.get(&field.name).cloned().unwrap_or(Value::Null);
                    // A secret is written empty: the file is a template, not a
                    // place a secret leaks to.
                    let value = if field.secret && value.is_string() {
                        Value::String(String::new())
                    } else {
                        value
                    };
                    written.insert(field.name.clone(), value);
                }
                let path = target.clone();
                let settings_for_write = settings.clone();
                plan.step(format!("write {}", path.display()), move || {
                    settings_for_write.write(&path, &written)
                })
                .transpose()?;
                Ok::<Value, Failure>(json!({
                    "file": target.display().to_string(),
                    "settings": found.values.len(),
                }))
            })
        })
}

/// The `<app> config` group: mounted on a root that declares settings, and
/// never exposed to agents.
pub(crate) fn group(app: &str, settings: &Settings) -> Builder {
    App::group("config")
        .help(CONFIG_HELP)
        .command(path(app.to_string(), settings.clone()))
        .command(list(app.to_string(), settings.clone()))
        .command(get(app.to_string(), settings.clone()))
        .command(set(app.to_string(), settings.clone()))
        .command(init(app.to_string(), settings.clone()))
}
