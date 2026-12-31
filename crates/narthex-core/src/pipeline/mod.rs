//! The pipeline: policy, DI, middleware and the executor seam (task-34).
//!
//! The core owns the run from the line to the exit code — doc-13 §2.3's
//! table, stage for stage: the argv stage finds the command (task-31),
//! policy admits the inputs, the hook chain wraps the command, the graph
//! builds the dependencies, the handler crosses, the value is written
//! through the renderers (task-33), and the failure — if there is one —
//! is reported with the taxonomy of decision-7 (task-32). Python touches
//! nothing except through [`Host`](crate::host::Host): its three body
//! crossings, plus conversion, terminal facts and declaration metadata.
//!
//! The entry is [`run`]: one document, one line, one host, a [`Report`].
//! It is an `async fn` and drives nothing itself — a pluggable
//! [`Executor`] does, and the deterministic [`ThreadExecutor`] is the one
//! the fixture suite runs on. The Python host is one host among those the
//! core accepts; `narthex-py` drives this same `run` from its own loop.

mod di;
mod executor;
mod middleware;
mod policy;
pub mod renderers;

pub use di::Resolver;
pub use executor::{Executor, ThreadExecutor};
pub use middleware::{Chain, Outcome, chain, run_after, run_before};
use policy::complete_all;
pub use policy::{complete, complete_prebound, known_arguments};

use std::collections::HashMap;

use serde_json::Value;

use crate::argv::{self, Bound, Options, Outcome as Line};
use crate::failures::Failure;
use crate::help;
use crate::host::{Cx, Function, FunctionKind, Host, Plan};
use crate::ir::model::{Descriptor, Document, Node, Return};
use crate::render::Layout;
use crate::render::json::json_line;
use crate::render::plain::Plain;
use crate::render::rich::Rich;
use crate::render::tsv;
use crate::render::value::Cell;

/// What one command line produced: its exit code and its records — what
/// Python's `drive` answers with.
pub struct Report {
    /// The status the process would exit with.
    pub exit_code: i32,
    /// Every value the command wrote, in write order.
    pub records: Vec<Value>,
    /// The failure that produced the status, when there was one.  Keeping the
    /// complete value (not only its printed body) lets embedders such as MCP
    /// report the same structured error without parsing stderr.
    pub failure: Option<Failure>,
}

/// The configuration of one run: the line, the environment it may read
/// values from, the version `--version` prints, and the layout its
/// human-readable output is drawn with — the app's release, which the IR
/// does not carry (doc-19 §9.8: declarations, not runs).
pub struct Config<'a> {
    /// The command line, as the user typed it.
    pub argv: &'a [String],
    /// The environment: only non-empty variables count (doc-18 §6).
    pub env: &'a HashMap<String, String>,
    /// What `--version` prints; empty or absent is `unknown`.
    pub version: Option<&'a str>,
    /// Which layout the app draws with (task-74): the plain view it has
    /// always had, or the rich one the reference's box table and tree are.
    pub layout: Layout,
}

/// Run one command line against one document, on one host: resolve the
/// line, admit the inputs, wrap the command in its hooks, build its
/// dependencies, call it, write what came back, and report a failure on
/// the way out. Never raises for a failure: it returns the exit code.
pub async fn run<H: Host>(document: &Document, config: &Config<'_>, host: &H) -> Report {
    // The root flags the error report needs, read the way Python's
    // `invoke` reads them — before anything can refuse the line.
    let options = argv::options_in(config.argv);
    host.configure(options.no_input, options.no_color);

    let unbuildable = document.node.full.is_none();
    let line = match argv::bind_with(
        &document.node,
        config.argv,
        config.env,
        |path, param, raw, what, item| host.convert(path, param, raw, what, item),
    ) {
        Ok(line) => line,
        Err(failure) => {
            // Python builds the tree before it resolves the line. A document
            // that does not build therefore reports its declaration problems,
            // not an unknown command or another argv refusal.
            let failure = if unbuildable {
                startup_failure(document)
            } else {
                failure
            };
            let code = failure_report(document, &options, config.layout, Some(&failure), host);
            host.finish();
            return Report {
                exit_code: code,
                records: Vec::new(),
                failure: Some(failure),
            };
        }
    };
    // `--version` is deliberately answered before the tree is built. Every
    // other answer, including help, follows the same startup path as Python.
    if unbuildable && !matches!(line, Line::Version) {
        let failure = startup_failure(document);
        let code = failure_report(document, &options, config.layout, Some(&failure), host);
        host.finish();
        return Report {
            exit_code: code,
            records: Vec::new(),
            failure: Some(failure),
        };
    }
    match line {
        // Answered before anything is built, and before anything is asked
        // of the host: a launcher can answer it from the manifest alone.
        Line::Version => {
            let version = config
                .version
                .filter(|text| !text.is_empty())
                .unwrap_or("unknown");
            host.stdout()
                .write(format!("{} {version}\n", document.node.name).as_bytes());
            host.finish();
            Report {
                exit_code: 0,
                records: Vec::new(),
                failure: None,
            }
        }
        // Help dominates everything the line got wrong (§11.2), and a
        // group with no command answers with its own.
        Line::Help { path, asked } => {
            if let Err(failure) =
                write_help(document, &path, asked, &options, config.layout, host).await
            {
                let code = failure_report(document, &options, config.layout, Some(&failure), host);
                host.finish();
                return Report {
                    exit_code: code,
                    records: Vec::new(),
                    failure: Some(failure),
                };
            }
            host.finish();
            Report {
                exit_code: 0,
                records: Vec::new(),
                failure: None,
            }
        }
        Line::Prompt { bound, .. } => run_command(document, *bound, config, host).await,
        Line::Run(bound) => run_command(document, bound, config, host).await,
    }
}

/// Run one command whose input values have already been converted by its
/// caller.  This is the non-argv counterpart of [`run`]: the path and values
/// are already bound, while policy, prompts for absent inputs, hooks,
/// dependencies, rendering and failure reporting remain the native pipeline.
pub async fn run_bound<H: Host>(
    document: &Document,
    bound: Bound,
    env: &HashMap<String, String>,
    layout: Layout,
    host: &H,
) -> Report {
    let options = bound.options.clone();
    host.configure(options.no_input, options.no_color);
    if document.node.full.is_none() {
        let failure = startup_failure(document);
        let code = failure_report(document, &options, layout, Some(&failure), host);
        host.finish();
        return Report {
            exit_code: code,
            records: Vec::new(),
            failure: Some(failure),
        };
    }
    let argv: [String; 0] = [];
    let config = Config {
        argv: &argv,
        env,
        version: None,
        layout,
    };
    run_command(document, bound, &config, host).await
}

/// The declaration problems of a problems-only document, in Python's
/// `StartupError.errors` spelling: the command path and the message, or just
/// the message when the problem has no path.
fn startup_failure(document: &Document) -> Failure {
    let errors = document
        .node
        .problems
        .iter()
        .map(|problem| {
            if problem.path.is_empty() {
                problem.message.clone()
            } else {
                format!("{}: {}", problem.path.join(" "), problem.message)
            }
        })
        .collect();
    Failure::startup(errors)
}

/// Run one command with its inputs already bound: policy, hooks, graph,
/// handler, unwind, after hooks — the engine's own order (engine.py),
/// with every body crossing the host.
async fn run_command<H: Host>(
    document: &Document,
    bound: Bound,
    config: &Config<'_>,
    host: &H,
) -> Report {
    let path = bound.path;
    let options = bound.options;
    // The command the line named: the binder found it, and this finds it
    // again under the same words.
    let Some(desc) = command_at(&document.node, &path) else {
        // The binder only answers `Run` for a line that names a command;
        // a document that changed under it would land here.
        let failure = Failure::internal(format!("{} is not a command", path.join(" ")));
        return Report {
            exit_code: failure_report(document, &options, config.layout, Some(&failure), host),
            records: Vec::new(),
            failure: Some(failure),
        };
    };
    host.configure(options.no_input, options.no_color);
    let caps = host.capabilities();
    let mut cx = Cx {
        dry_run: options.dry_run,
        path: &path,
        caps,
        plan: Plan::new(options.dry_run),
        origins: Vec::new(),
    };

    let mut values = bound.values;
    let mut origins = bound.origins;
    let mut error: Option<Failure> = None;
    let mut records: Vec<Value> = Vec::new();

    // An argument the command does not declare never reaches the handler.
    if let Err(failure) = known_arguments(desc, &values) {
        error = Some(failure);
    }

    // The settings stage (doc-31 §4) splits a portable config half from a
    // Python-shaped model; the IR carries the declarations, not a loaded
    // model. A host that loads the model itself (Python's Host, before any
    // body runs) may run such a document; any other host is refused here
    // rather than silently run without its settings.
    if error.is_none()
        && !host.settings_in_host()
        && matches!(document.node.settings, Some(Some(_)))
    {
        error = Some(Failure::internal(
            "the settings stage runs in Python (doc-31 §4)",
        ));
    }

    // The hooks that wrap this command: the resolved node's own list, and
    // the nodes themselves for the renderer lookup that walks them.
    let hooks = chain(&document.node, &path);
    let chain_nodes = renderers::nodes(&document.node, &path);
    if error.is_none()
        && let Err(failure) = run_before(&hooks.before, host, &cx).await
    {
        error = Some(failure);
    }

    // The inputs are completed in declaration order with the same resolver
    // used by the command's declared dependencies. This is where a selected
    // default factory runs, before any later prompt or provider.
    let mut resolver = Resolver::new(host, cx.clone());
    if error.is_none()
        && let Err(failure) = complete_all(
            desc,
            &mut values,
            &mut origins,
            config.env,
            host,
            &cx,
            &mut resolver,
        )
        .await
    {
        error = Some(failure);
    }

    // The binder and the prompt stage have now settled every input. Make
    // that provenance available to the handler and to after hooks, while
    // before hooks still see the empty provenance of a fresh invocation.
    cx.origins = origins
        .iter()
        .map(|origin| (origin.name.clone(), origin.source.as_str().to_owned()))
        .collect();

    // The graph: dependencies resolve as the slots ask for them, cached
    // once per invocation, fresh when the slot says so. The IR names a
    // dependency by its provider, not by the handler's parameter, so its
    // value rides into the crossing under the provider's own key and the
    // host maps it onto the signature it holds.
    if error.is_none() {
        for (index, dependency) in desc.depends.iter().enumerate() {
            let function = Function::new(
                dependency.module.clone().unwrap_or_default(),
                dependency.qualname.clone().unwrap_or_default(),
                FunctionKind::Provider,
            );
            match resolver.resolve(&function, dependency.use_cache).await {
                Ok(value) => {
                    // Keep the original provider key for the Rust facade's
                    // public body contract, and add a declaration-indexed
                    // alias for Python's transport. The alias is not a cache
                    // key: two slots may name one provider with different
                    // cache policies and still receive distinct values.
                    values.insert(function.key(), value.clone());
                    values.insert(format!("{}#{index}", function.key()), value);
                }
                Err(failure) => {
                    error = Some(failure);
                    break;
                }
            }
        }
    }

    // The handler: the values are ours, the body is the host's.
    if error.is_none() {
        let function = Function::new(
            desc.module.clone().unwrap_or_default(),
            desc.qualname.clone().unwrap_or_default(),
            FunctionKind::Handler,
        );
        let outcome = host.call(&function, values, &cx).await;
        // The plan of a dry run goes out before the result, where Python's
        // outermost `with plan:` block exits: what was declared, if anything.
        emit_plan(&mut records, &cx.plan, &options, host);
        match outcome {
            Ok(value) => {
                // `None` is not a record, the way Python's `_write_result`
                // writes nothing for a handler that returned nothing.
                if !value.is_null()
                    && let Err(failure) = emit(
                        &mut records,
                        value,
                        &options,
                        caps,
                        config.layout,
                        host,
                        Some(&desc.returns),
                        &chain_nodes,
                        &cx,
                    )
                    .await
                {
                    error = Some(failure);
                }
            }
            Err(failure) => {
                // A silent exit may carry records that the command has already
                // decided to produce (for example, a check report followed by
                // status 1). Write them through the ordinary renderer before
                // suppressing the failure report.
                let pending = failure.records.clone();
                for value in pending {
                    if let Err(emit_failure) = emit(
                        &mut records,
                        value,
                        &options,
                        caps,
                        config.layout,
                        host,
                        Some(&desc.returns),
                        &chain_nodes,
                        &cx,
                    )
                    .await
                    {
                        error = Some(emit_failure);
                        break;
                    }
                }
                if error.is_none() {
                    error = Some(failure);
                }
            }
        }
    }

    // The unwind: every generator closes in reverse order, the run's
    // failure thrown in, an unwind failure replacing it.
    error = resolver.aclose(error).await;

    // After hooks see the outcome whether the command succeeded, failed
    // or was refused — and the first failure wins: a hook's failure only
    // lands on a run that had not failed already.
    let outcome = Outcome {
        exit_code: error.as_ref().map(|failure| failure.exit_code).unwrap_or(0),
        records: records.clone(),
        error: error.clone(),
    };
    let after_failure = run_after(&hooks.after, &outcome, host, &cx).await;
    if error.is_none()
        && let Some(failure) = after_failure
    {
        error = Some(failure);
    }

    let code = failure_report(document, &options, config.layout, error.as_ref(), host);
    host.finish();
    Report {
        exit_code: code,
        records,
        failure: error,
    }
}

/// The view of one layout at the terminal's facts: the two output
/// implementations the reference ships, behind one name (task-74).
fn drawn(layout: Layout, caps: crate::host::Capabilities) -> View {
    match layout {
        Layout::Plain => View::Plain(Plain {
            width: caps.width.max(1),
        }),
        Layout::Rich => View::Rich(Rich {
            width: caps.width.max(1),
            unicode: caps.unicode,
        }),
    }
}

/// The view the engine draws through: which of the two layouts, and its
/// facts. `view` and `tree` are the port, so the pipeline asks one thing.
enum View {
    /// `output/plain.py`.
    Plain(Plain),
    /// `output/rich.py`.
    Rich(Rich),
}

impl View {
    /// One value as the built-in view of this layout.
    fn view(&self, value: &Cell) -> String {
        match self {
            View::Plain(plain) => plain.view(value),
            View::Rich(rich) => rich.view(value),
        }
    }

    /// A nested value as the tree of this layout -- the failure report.
    fn tree(&self, value: &Cell) -> String {
        match self {
            View::Plain(plain) => plain.tree(value),
            View::Rich(rich) => rich.tree(value),
        }
    }
}

/// Write the plan of a dry run through the output channel (Python's
/// `emit_plan`): `would ...` lines for a person, one `{"dry_run": true,
/// "steps": [...]}` record under `--json` -- and the record in the run's
/// records either way, so an after hook sees a run that did something.
fn emit_plan<H: Host>(records: &mut Vec<Value>, plan: &Plan, options: &Options, host: &H) {
    let steps = plan.steps();
    if steps.is_empty() {
        return;
    }
    let record = serde_json::json!({"dry_run": true, "steps": steps});
    records.push(record.clone());
    let line = json_line(&Cell::decode(&record)).unwrap_or_default();
    let mut text = String::new();
    if options.json {
        text.push_str(&line);
        text.push('\n');
    } else {
        for step in &steps {
            text.push_str(&format!("would {step}\n"));
        }
    }
    let out = host.stdout();
    out.write(text.as_bytes());
    out.flush();
}

/// Write one record: one JSON line under `--json`, else the app's own
/// renderer when it registered one for the declared type (task-72), else
/// the built-in view — the tab-separated records of a pipe, the plain view
/// of a terminal or `--table`. `None` never reaches here; the caller
/// filtered it.
// The eight arguments are the run's own: the record and where it goes, the
// declaration that decides how, and the chain the lookup walks.
#[allow(clippy::too_many_arguments)]
async fn emit<H: Host>(
    records: &mut Vec<Value>,
    value: Value,
    options: &Options,
    caps: crate::host::Capabilities,
    layout: Layout,
    host: &H,
    returns: Option<&Return>,
    chain: &[&Node],
    cx: &Cx<'_>,
) -> Result<(), Failure> {
    records.push(value.clone());
    let cell = Cell::decode(&value);
    let out = host.stdout();
    if options.json {
        let line = json_line(&cell).map_err(|error| Failure::internal(error.message))?;
        out.write(format!("{line}\n").as_bytes());
    } else {
        // A shape's own renderer is its author's decision and always wins
        // (`render_text`); what follows is the built-in view: a terminal or
        // `--table` gets it, and a pipe gets the records a program can cut.
        let text = match renderers::find(chain, returns) {
            Some((renderer, per_item)) => render(host, renderer, &value, per_item, cx).await?,
            None if options.table || caps.tty => {
                // The output port is Python-shaped I/O. Ask the host first;
                // other hosts keep the core's plain or rich layout.
                match host.view(&value, cx).await? {
                    Some(text) => text,
                    None => drawn(layout, caps).view(&cell),
                }
            }
            None => match tsv::records(&cell, true, None) {
                Some(records) => records,
                None => drawn(layout, caps).view(&cell),
            },
        };
        if !text.is_empty() {
            let mut bytes = text;
            if !bytes.ends_with('\n') {
                bytes.push('\n');
            }
            out.write(bytes.as_bytes());
        }
    }
    out.flush();
    Ok(())
}

/// One registered renderer's text for one record, or one line per item
/// when the renderer was registered for the item type of a list.
async fn render<H: Host>(
    host: &H,
    renderer: &crate::ir::model::Renderer,
    value: &Value,
    per_item: bool,
    cx: &Cx<'_>,
) -> Result<String, Failure> {
    let function = Function::new(
        renderer.module.clone().unwrap_or_default(),
        renderer.qualname.clone().unwrap_or_default(),
        FunctionKind::Renderer,
    );
    if per_item {
        let items: Vec<Value> = match value {
            Value::Array(items) => items.clone(),
            other => vec![other.clone()],
        };
        let mut lines: Vec<String> = Vec::with_capacity(items.len());
        for item in items {
            lines.push(cross(host, &function, item, cx).await?);
        }
        return Ok(lines.join("\n"));
    }
    cross(host, &function, value.clone(), cx).await
}

/// One renderer crossing: the value under `value`, the text answered back.
async fn cross<H: Host>(
    host: &H,
    function: &Function,
    value: Value,
    cx: &Cx<'_>,
) -> Result<String, Failure> {
    let mut args = serde_json::Map::new();
    args.insert("value".to_string(), value);
    match host.call(function, args, cx).await? {
        Value::String(text) => Ok(text),
        other => Err(Failure::internal(format!(
            "the renderer {} answers with {other}, not text",
            function.qualname
        ))),
    }
}

/// The help of one node: the rendered text, or the JSON document of the
/// help tree under `--json` — both written to stdout, both an exit 0.
async fn write_help<H: Host>(
    document: &Document,
    path: &[String],
    asked: bool,
    options: &Options,
    layout: Layout,
    host: &H,
) -> Result<(), Failure> {
    let out = host.stdout();
    if !options.json {
        let cx = Cx {
            dry_run: options.dry_run,
            path,
            caps: host.capabilities(),
            plan: Plan::new(options.dry_run),
            origins: Vec::new(),
        };
        if let Some(text) = host.help(path, asked, &cx).await? {
            out.write(text.as_bytes());
            out.flush();
            return Ok(());
        }
    }
    if options.json {
        let node = node_at(&document.node, path);
        let (mut commands, mut apps) = (Vec::new(), Vec::new());
        if let Some(full) = node.and_then(|node| node.full.as_ref()) {
            commands = full
                .commands
                .iter()
                .map(|mount| mount.name.clone())
                .collect();
            apps = full.apps.iter().map(|node| node.name.clone()).collect();
        }
        commands.sort();
        apps.sort();
        // A help flag and a group with no command answer different
        // questions, and `asked` is what tells them apart (`_help_tree`).
        let is_app = !commands.is_empty() || !apps.is_empty();
        let usage = format!(
            "{}{}",
            path.join(" "),
            if is_app {
                " [<command>] [options]"
            } else {
                " [options]"
            }
        );
        let tree = serde_json::json!({
            "help": {
                "app": document.node.name,
                "node": path,
                "asked": asked,
                "usage": usage,
                "commands": commands,
                "apps": apps,
            }
        });
        out.write(format!("{}\n", py_dumps(&tree)).as_bytes());
    } else {
        // Built-in help is entirely native.  A Python host returns `None`
        // for the stock template/output pair; custom Jinja templates and
        // output ports take the host branch above and keep their extensions.
        let context = help::context(&document.node, path);
        let rendered = help::render(&context);
        let text = if layout == Layout::Rich {
            help::wrap(&rendered, host.capabilities().width.max(1))
        } else if rendered.ends_with('\n') {
            rendered
        } else {
            format!("{rendered}\n")
        };
        out.write(text.as_bytes());
    }
    out.flush();
    Ok(())
}

/// Report `error` on stderr and answer with its exit code: the JSON
/// object under `--json`, the tree under the program's name otherwise —
/// Python's `report`, over decision-7's taxonomy. A run that succeeded
/// reports nothing and answers 0.
fn failure_report<H: Host>(
    document: &Document,
    options: &Options,
    layout: Layout,
    error: Option<&Failure>,
    host: &H,
) -> i32 {
    let Some(failure) = error else {
        return 0;
    };
    // Python's `report` returns before it writes for these two: a `SystemExit`
    // has already said what it wanted to say, and a closed pipe has nowhere
    // left to write to. The status is the whole answer in both cases.
    if failure.code == "SystemExit" || failure.code == "BrokenPipeError" {
        return failure.exit_code;
    }
    let out = host.stderr();
    if options.json {
        let body = serde_json::json!({ "error": failure.body() });
        out.write(format!("{}\n", py_dumps(&body)).as_bytes());
    } else {
        // The tree of `error`, `hint` and `caused by` under the program's
        // name — `output.tree` in the layout the app asked for.
        let mut tree = serde_json::Map::new();
        tree.insert(document.node.name.clone(), failure.nodes());
        let value = Cell::decode(&Value::Object(tree));
        let text = match layout {
            Layout::Plain => {
                let plain = Plain {
                    width: host.capabilities().width.max(1),
                };
                plain.tree(&value)
            }
            Layout::Rich => drawn(layout, host.capabilities()).tree(&value),
        };
        out.write(format!("{text}\n").as_bytes());
    }
    out.flush();
    failure.exit_code
}

/// The command under `path`: descend the apps the way the walk did, and
/// answer with the descriptor the last word names — a mount's, or the
/// node's own.
fn command_at<'a>(root: &'a Node, path: &[String]) -> Option<&'a Descriptor> {
    let mut current = root;
    for word in path.iter().skip(1) {
        let full = current.full.as_ref()?;
        if let Some(child) = full.apps.iter().find(|node| &node.name == word) {
            current = child;
            continue;
        }
        return full
            .commands
            .iter()
            .find(|mount| &mount.name == word)
            .map(|mount| &mount.command);
    }
    current.full.as_ref()?.command.as_ref()
}

/// The node under `path`, when it is an app or a group — a mount hangs
/// under its parent and has no node of its own in the document.
fn node_at<'a>(root: &'a Node, path: &[String]) -> Option<&'a Node> {
    let mut current = root;
    for word in path.iter().skip(1) {
        let full = current.full.as_ref()?;
        current = full.apps.iter().find(|node| &node.name == word)?;
    }
    Some(current)
}

/// `json.dumps`' own spelling: `, ` and `: ` between members, the
/// reference's escapes, no ASCII escaping — what the help document and
/// the failure report are written with.
fn py_dumps(value: &Value) -> String {
    let mut out = String::new();
    write_py(&mut out, value);
    out
}

fn write_py(out: &mut String, value: &Value) {
    match value {
        Value::Null => out.push_str("null"),
        Value::Bool(true) => out.push_str("true"),
        Value::Bool(false) => out.push_str("false"),
        Value::Number(number) => out.push_str(&number.to_string()),
        Value::String(text) => {
            out.push_str(&serde_json::to_string(text).expect("a string encodes"))
        }
        Value::Array(items) => {
            out.push('[');
            for (index, item) in items.iter().enumerate() {
                if index > 0 {
                    out.push_str(", ");
                }
                write_py(out, item);
            }
            out.push(']');
        }
        Value::Object(map) => {
            out.push('{');
            for (index, (key, item)) in map.iter().enumerate() {
                if index > 0 {
                    out.push_str(", ");
                }
                out.push_str(&serde_json::to_string(key).expect("a key encodes"));
                out.push_str(": ");
                write_py(out, item);
            }
            out.push('}');
        }
    }
}
