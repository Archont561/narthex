//! The builder: how a Rust author assembles an app, and what the macros
//! expand to (task-35).
//!
//! Python declares an app by decorating functions; Rust has no reflection,
//! so the same app is *assembled*: [`App::builder`] collects commands,
//! providers and middleware, [`Builder::build`] turns them into the IR
//! document the pipeline runs and the body registry the Host crossings
//! reach. The attribute macros of task-36 are a thin expansion over these
//! very calls — [`Application`] is the trait their expansion implements —
//! so the builder is the one authoring surface every Rust spelling shares
//! (doc-30 §6's embedder rule: the API works without any macros at all).
//!
//! ```
//! use narthex::{App, Command};
//!
//! let app = App::builder("demo")
//!     .command(
//!         Command::new("greet")
//!             .summary("Say hello.")
//!             .handler("demo", "greet", |_| async { Ok(narthex::serde_json::json!("hi")) }),
//!     )
//!     .build();
//! assert_eq!(app.document().node.name, "demo");
//! ```

use std::collections::HashMap;
use std::sync::Arc;

use narthex_core::argv::ConversionType;
use narthex_core::failures::Failure;
use narthex_core::host::{
    BoxFuture, Function, FunctionKind, Host, ParamNeed, Plan, Provided, ProviderParam,
};
use narthex_core::ir::model::{
    self, Dependency, Descriptor, Document, Full, Hook, Input, Mount, Node, Problem, Renderer,
    Return,
};
use narthex_core::render::Layout;
use narthex_core::serde_json::{Map, Value};

/// What a body answers with: the record the run writes, or the failure that
/// ended it. `BoxFuture` of the crossing's own shape, named so that the
/// signatures below stay readable.
pub type Answer = BoxFuture<'static, Result<Value, Failure>>;

/// A command-input conversion from one raw token to the JSON representation
/// used by the pipeline. The representation is then read by the parameter's
/// [`FromValue`](crate::FromValue) implementation when a Rust handler runs.
/// Converters are host-side registration, not fields in the IR document.
pub type Converter = Arc<dyn Fn(&str) -> Result<Value, Failure> + Send + Sync>;

/// A handler or hook body: what a `call` crossing runs. The arguments are
/// the ones the pipeline built — inputs under their parameter names,
/// dependency values under the provider's `module:qualname` — and the
/// value that comes back is the record the run writes, `null` for none.
///
/// The plan comes first because both crossings are handed the invocation's
/// one (Python's `plan: Plan` annotation): a body that does not write takes
/// [`Command::handler`] and never sees it, and one that does takes a
/// `_plan` parameter — [`Command::handler_plan`] — where it declares its
/// steps.
pub type Body = Box<dyn Fn(Plan, Map<String, Value>) -> Answer + Send + Sync>;

/// A provider's `Run` phase: the value it produced and, for a generator,
/// how to unwind it. The `Plan` phase is the signature [`Provider`] holds.
pub type Produces =
    Box<dyn Fn(Map<String, Value>) -> BoxFuture<'static, Result<Provided, Failure>> + Send + Sync>;

/// A plain body as a crossing's body: the plan is the invocation's, and a
/// body that does not write declares nothing with it.
fn plain<F, Fut>(body: F) -> Body
where
    F: Fn(Map<String, Value>) -> Fut + Send + Sync + 'static,
    Fut: Future<Output = Result<Value, Failure>> + Send + 'static,
{
    Box::new(move |_plan, args| -> Answer { Box::pin(body(args)) })
}

/// A body that writes, told about its run: Python's `plan: Plan` argument,
/// and `plan.dry_run()` for the `ctx.dry` a conditional read needs.
fn planned<F, Fut>(body: F) -> Body
where
    F: Fn(Plan, Map<String, Value>) -> Fut + Send + Sync + 'static,
    Fut: Future<Output = Result<Value, Failure>> + Send + 'static,
{
    Box::new(move |plan, args| -> Answer { Box::pin(body(plan, args)) })
}

/// A body that needs the host it runs on: the streams, which a plain body
/// cannot reach. The future borrows the host for the call's own lifetime.
#[cfg_attr(not(feature = "cli"), allow(dead_code))]
pub(crate) type Hosted = Box<
    dyn for<'host> Fn(
            &'host dyn Host,
            Plan,
            Map<String, Value>,
        ) -> BoxFuture<'host, Result<Value, Failure>>
        + Send
        + Sync,
>;

/// One registered body: a `call` body, or a provider's plan plus run.
/// The `cli` host reads these fields; without it they remain stored with the
/// assembled application for hosts that use the library surface directly.
#[cfg_attr(not(feature = "cli"), allow(dead_code))]
pub(crate) enum Entry {
    /// A handler or hook, reached through `call`.
    Function(Body),
    /// A provider: what its signature asks for, and what its body makes.
    Provider {
        needs: Vec<ProviderParam>,
        run: Produces,
    },
    /// A body the `cli` host answers itself, because it needs the streams:
    /// `<app> shell install` says what to do with the script it wrote, and
    /// only a host holds the stdout that goes to (task-94).
    Hosted(Hosted),
    /// The session behind `<app> shell`, which reads its lines from a
    /// [`LineSource`](narthex_core::host::LineSource): a stream no body can
    /// be handed (task-94).
    Session,
}

/// What a macro's expansion implements: the app, assembled with the
/// builder. `#[app]` (task-36) generates this impl, its body the builder
/// calls spelled out — the builder is the target of the macro expansion
/// (task-35 AC#4) — and `narthex::run::<T>()` is what consumes it.
pub trait Application {
    /// The app this application is, assembled with [`App::builder`].
    fn app() -> App;
}

/// What a `#[commands] impl` block expands to (task-36): the commands a
/// type contributes, as builder calls. `#[app(..., commands)]` chains
/// this onto its own declarations, so the macros stay a thin expansion
/// over the builder (doc-30 §6's embedder rule) — and an app that asks
/// for `commands` without the impl is the compiler's own error, worded
/// here.
#[diagnostic::on_unimplemented(
    message = "`#[app(..., commands)]` needs a `#[commands] impl` block declaring commands for `{Self}`",
    label = "no `#[commands] impl` for this type"
)]
pub trait Commands {
    /// The commands this type declares, appended to the builder.
    fn commands(builder: Builder) -> Builder;
}

/// An assembled application: the IR document the pipeline runs, the bodies
/// its crossings reach, and the version `--version` prints (which the IR
/// does not carry — declarations, not runs; doc-19 §9.8).
pub struct App {
    document: Document,
    #[cfg_attr(not(feature = "cli"), allow(dead_code))]
    bodies: HashMap<String, Entry>,
    /// Type-name converters registered by the application builder.
    converters: HashMap<String, Converter>,
    /// Per-input converters, keyed by the command path and parameter name.
    input_converters: HashMap<(Vec<String>, String), Converter>,
    version: Option<String>,
    layout: Layout,
    /// The settings model this app declared, when it declared one (task-95):
    /// the host serves the `config` group from it.
    settings: Option<crate::settings::Settings>,
    /// The agent surface this app declared, when it declared one (task-96):
    /// the host serves the `agents` group from it.
    agent: Option<crate::agents::Agent>,
}

impl App {
    /// The builder of an app called `name`: the root of the tree, the
    /// declarations go on, [`Builder::build`] finishes.
    pub fn builder(name: impl Into<String>) -> Builder {
        Builder {
            kind: "app",
            name: name.into(),
            help: String::new(),
            version: None,
            hooks: Vec::new(),
            commands: Vec::new(),
            default_command: None,
            apps: Vec::new(),
            providers: Vec::new(),
            renderers: Vec::new(),
            converters: HashMap::new(),
            layout: Layout::default(),
            settings: None,
            agent: None,
            mcp: None,
        }
    }

    /// The builder of a command group that can be mounted with
    /// [`Builder::include`]. Groups have the same commands and inputs as an
    /// app, but no root-only settings body or automatically mounted shell.
    /// This is the Rust spelling of Python's `CommandGroup`.
    pub fn group(name: impl Into<String>) -> Builder {
        Builder {
            kind: "group",
            name: name.into(),
            help: String::new(),
            version: None,
            hooks: Vec::new(),
            commands: Vec::new(),
            default_command: None,
            apps: Vec::new(),
            providers: Vec::new(),
            renderers: Vec::new(),
            converters: HashMap::new(),
            layout: Layout::default(),
            settings: None,
            agent: None,
            mcp: None,
        }
    }

    /// The settings model this app declared, when it declared one.
    pub fn settings(&self) -> Option<&crate::settings::Settings> {
        self.settings.as_ref()
    }

    /// The agent surface this app declared, when it declared one.
    pub fn agent(&self) -> Option<&crate::agents::Agent> {
        self.agent.as_ref()
    }

    /// The document of this app: the manifest `--help` answers from and
    /// the tree the binder walks.
    pub fn document(&self) -> &Document {
        &self.document
    }

    /// Convert one raw token with this app's registered converters.
    ///
    /// A converter declared on one [`Param`] wins over the type registry;
    /// otherwise the type's converter runs item by item for a repeated input.
    /// With no matching registration, the core's built-in conversion applies.
    /// A [`Host`](crate::host::Host) can delegate its [`convert`](crate::host::Host::convert)
    /// method here, so custom hosts get the same registry as the crate's native runner.
    pub fn convert(
        &self,
        path: &[String],
        param: &Input,
        raw: &str,
        what: &str,
        item: bool,
    ) -> Result<Value, Failure> {
        if let Some(convert) = self
            .input_converters
            .get(&(path.to_vec(), param.name.clone()))
        {
            return convert(raw);
        }
        let type_name = conversion_name(&param.r#type, item);
        if let Some(convert) = self.converters.get(&type_name) {
            return convert(raw);
        }
        crate::host::convert_input(param, raw, what, item)
    }

    /// What `--version` prints; empty or absent is `unknown`.
    pub fn version(&self) -> Option<&str> {
        self.version.as_deref()
    }

    /// Which layout this app's human-readable output is drawn with: the
    /// reference's `App(..., output=...)`, decided when the app is built.
    pub fn layout(&self) -> Layout {
        self.layout
    }

    /// The body a crossing looks up under `module:qualname`.
    #[cfg_attr(not(feature = "cli"), allow(dead_code))]
    pub(crate) fn entry(&self, key: &str) -> Option<&Entry> {
        self.bodies.get(key)
    }
}

/// One renderer as declared: the IR it becomes, and the body behind it.
struct Registered {
    renderer: Renderer,
    body: Body,
}

/// One hook as declared: the IR it becomes, and the body behind it.
struct Hooked {
    hook: Hook,
    body: Body,
}

/// One provider as declared: where it is filed, and what it is.
struct Providered {
    module: String,
    qualname: String,
    provider: Provider,
}

/// The builder of one node: declarations in, [`App`] out.
///
/// Every method consumes and returns `self`, so a declaration reads in
/// the order it runs: `.before(...)`, `.command(...)`, `.include(...)`.
/// [`Builder::build`] composes the hook chain the way Python's document
/// builder does — a parent's hooks inherited into every child, before
/// hooks root inwards, after hooks innermost outwards — and mounts the
/// `shell` service group every app has, so the document this assembles
/// is the document `App(...).document()` writes.
pub struct Builder {
    /// `app` for what an author declares, `group` for a service's own
    /// node (the reference spells the two apart; so does this).
    kind: &'static str,
    name: String,
    help: String,
    version: Option<String>,
    /// Which layout the app draws with; `Layout::Plain` until asked.
    layout: Layout,
    hooks: Vec<Hooked>,
    commands: Vec<Command>,
    default_command: Option<Command>,
    apps: Vec<Builder>,
    providers: Vec<Providered>,
    renderers: Vec<Registered>,
    /// Type-name converters shared by the assembled application.
    converters: HashMap<String, Converter>,
    /// The settings model of this node: a root's own, and what mounts the
    /// `config` group beside the `shell` one (task-95).
    settings: Option<crate::settings::Settings>,
    /// The agent surface of this node (task-96): whether it mounts the
    /// `agents` group, and what that group is told about itself.
    agent: Option<crate::agents::Agent>,
    /// Whether an agent may call this node's own commands: the author's own
    /// `mcp=`, which a group carries and its children inherit (task-96).
    mcp: Option<bool>,
}

impl Builder {
    /// What `--version` prints for this app.
    pub fn version(mut self, version: impl Into<String>) -> Self {
        self.version = Some(version.into());
        self
    }

    /// Which layout the app's human-readable output is drawn with
    /// (task-74): `Layout::Rich` is the reference's box table and tree, the
    /// drawing an app gets there when the Rich extra is installed. The
    /// default here is `Layout::Plain`, because Rust has no extra to
    /// install: an app asks for the rich drawing instead of inheriting it.
    pub fn output(mut self, layout: Layout) -> Self {
        self.layout = layout;
        self
    }

    /// The node's help: the line under its name in the parent's list.
    pub fn help(mut self, help: impl Into<String>) -> Self {
        self.help = help.into();
        self
    }

    /// Declare this app's settings: the typed model, how its files are read,
    /// and the `config` group that reads and writes them (task-95).
    ///
    /// A root that declares settings carries them in its IR and mounts
    /// `<app> config`, the way the reference mounts the service; a group
    /// cannot, because settings belong to the app that loads them.
    pub fn settings(mut self, settings: crate::settings::Settings) -> Self {
        self.settings = Some(settings);
        self
    }

    /// Declare the agent surface: what an agent may call, and the `agents`
    /// group that serves it (task-96).
    pub fn agent(mut self, agent: crate::agents::Agent) -> Self {
        self.agent = Some(agent);
        self
    }

    /// Whether an agent may call this group's commands. A group that says
    /// nothing is closed; the commands inside it inherit the answer unless
    /// they give their own (task-96).
    pub fn mcp(mut self, exposed: bool) -> Self {
        self.mcp = Some(exposed);
        self
    }

    /// Register a converter for an IR type name. The converter receives one
    /// raw command-line token and returns the JSON representation that the
    /// parameter's [`FromValue`](crate::FromValue) implementation reads. If no
    /// converter is registered, the core's built-in conversion is used.
    ///
    /// The first registration for a type wins, matching Python's converter
    /// registry order. Converters are registration data, so they do not alter
    /// the IR document or its strict schema.
    pub fn converter<F>(mut self, type_name: impl Into<String>, convert: F) -> Self
    where
        F: Fn(&str) -> Result<Value, Failure> + Send + Sync + 'static,
    {
        self.converters
            .entry(type_name.into())
            .or_insert_with(|| Arc::new(convert));
        self
    }

    /// A renderer for one declared type (task-72): the app says how one of
    /// its own shapes reads to a person, and the pipeline asks for it
    /// before the framework's own view — per item when the command returns
    /// a list of that type. The body is filed under `module:qualname` and
    /// receives the record under `value`; the text it answers with is what
    /// is written.
    pub fn renderer<F, Fut>(mut self, name: &str, module: &str, qualname: &str, body: F) -> Self
    where
        F: Fn(Map<String, Value>) -> Fut + Send + Sync + 'static,
        Fut: Future<Output = Result<Value, Failure>> + Send + 'static,
    {
        self.renderers.push(Registered {
            renderer: Renderer {
                kind: "renderer".to_string(),
                name: name.to_string(),
                module: Some(module.to_string()),
                qualname: Some(qualname.to_string()),
                file: None,
                line: None,
                source: None,
                returns: Return {
                    kind: "return".to_string(),
                    r#type: Some("str".to_string()),
                    qualnames: Vec::new(),
                },
            },
            body: plain(body),
        });
        self
    }

    /// A renderer declared at `file:line` (task-97); the twin of
    /// [`Builder::renderer`].
    pub fn renderer_at<F, Fut>(
        mut self,
        name: &str,
        module: &str,
        qualname: &str,
        file: &str,
        line: u32,
        body: F,
    ) -> Self
    where
        F: Fn(Map<String, Value>) -> Fut + Send + Sync + 'static,
        Fut: Future<Output = Result<Value, Failure>> + Send + 'static,
    {
        self.renderers.push(Registered {
            renderer: Renderer {
                kind: "renderer".to_string(),
                name: name.to_string(),
                module: Some(module.to_string()),
                qualname: Some(qualname.to_string()),
                file: Some(file.to_string()),
                line: Some(i64::from(line)),
                source: None,
                returns: Return {
                    kind: "return".to_string(),
                    r#type: Some("str".to_string()),
                    qualnames: Vec::new(),
                },
            },
            body: plain(body),
        });
        self
    }

    /// A before hook: from the root app inwards, before any input is
    /// asked for. The body is filed under `module:qualname` — the names
    /// the IR carries and the crossing looks the body up by.
    pub fn before<F, Fut>(mut self, module: &str, qualname: &str, body: F) -> Self
    where
        F: Fn(Map<String, Value>) -> Fut + Send + Sync + 'static,
        Fut: Future<Output = Result<Value, Failure>> + Send + 'static,
    {
        self.hooks.push(Hooked {
            hook: hook(module, qualname, "before", None),
            body: plain(body),
        });
        self
    }

    /// An after hook: from the innermost app outwards, when the command
    /// has ended — handed the outcome, whether it succeeded or failed.
    pub fn after<F, Fut>(mut self, module: &str, qualname: &str, body: F) -> Self
    where
        F: Fn(Map<String, Value>) -> Fut + Send + Sync + 'static,
        Fut: Future<Output = Result<Value, Failure>> + Send + 'static,
    {
        self.hooks.push(Hooked {
            hook: hook(module, qualname, "after", None),
            body: plain(body),
        });
        self
    }

    /// A before hook that reads the run: Python's `ctx` and `plan` arrive as
    /// one `Plan` here, because Rust has no annotation to inject — its
    /// `dry_run()` is `ctx.dry`, and its steps join the invocation's plan.
    pub fn before_plan<F, Fut>(mut self, module: &str, qualname: &str, body: F) -> Self
    where
        F: Fn(Plan, Map<String, Value>) -> Fut + Send + Sync + 'static,
        Fut: Future<Output = Result<Value, Failure>> + Send + 'static,
    {
        self.hooks.push(Hooked {
            hook: hook(module, qualname, "before", None),
            body: planned(body),
        });
        self
    }

    /// An after hook that reads the run, the way `before_plan` does.
    pub fn after_plan<F, Fut>(mut self, module: &str, qualname: &str, body: F) -> Self
    where
        F: Fn(Plan, Map<String, Value>) -> Fut + Send + Sync + 'static,
        Fut: Future<Output = Result<Value, Failure>> + Send + 'static,
    {
        self.hooks.push(Hooked {
            hook: hook(module, qualname, "after", None),
            body: planned(body),
        });
        self
    }

    /// A before hook declared at `file:line` (task-97): what a macro expansion
    /// calls, so the IR names where the hook is written the way a command's
    /// does. `before` is the same declaration for a caller that builds by hand.
    pub fn before_at<F, Fut>(
        mut self,
        module: &str,
        qualname: &str,
        file: &str,
        line: u32,
        body: F,
    ) -> Self
    where
        F: Fn(Map<String, Value>) -> Fut + Send + Sync + 'static,
        Fut: Future<Output = Result<Value, Failure>> + Send + 'static,
    {
        self.hooks.push(Hooked {
            hook: hook(module, qualname, "before", Some((file, line))),
            body: plain(body),
        });
        self
    }

    /// An after hook declared at `file:line`; the twin of [`Builder::after`].
    pub fn after_at<F, Fut>(
        mut self,
        module: &str,
        qualname: &str,
        file: &str,
        line: u32,
        body: F,
    ) -> Self
    where
        F: Fn(Map<String, Value>) -> Fut + Send + Sync + 'static,
        Fut: Future<Output = Result<Value, Failure>> + Send + 'static,
    {
        self.hooks.push(Hooked {
            hook: hook(module, qualname, "after", Some((file, line))),
            body: plain(body),
        });
        self
    }

    /// A planned before hook declared at `file:line`; the twin of
    /// [`Builder::before_plan`].
    pub fn before_plan_at<F, Fut>(
        mut self,
        module: &str,
        qualname: &str,
        file: &str,
        line: u32,
        body: F,
    ) -> Self
    where
        F: Fn(Plan, Map<String, Value>) -> Fut + Send + Sync + 'static,
        Fut: Future<Output = Result<Value, Failure>> + Send + 'static,
    {
        self.hooks.push(Hooked {
            hook: hook(module, qualname, "before", Some((file, line))),
            body: planned(body),
        });
        self
    }

    /// A planned after hook declared at `file:line`; the twin of
    /// [`Builder::after_plan`].
    pub fn after_plan_at<F, Fut>(
        mut self,
        module: &str,
        qualname: &str,
        file: &str,
        line: u32,
        body: F,
    ) -> Self
    where
        F: Fn(Plan, Map<String, Value>) -> Fut + Send + Sync + 'static,
        Fut: Future<Output = Result<Value, Failure>> + Send + 'static,
    {
        self.hooks.push(Hooked {
            hook: hook(module, qualname, "after", Some((file, line))),
            body: planned(body),
        });
        self
    }

    /// A command under this node, in declaration order.
    pub fn command(mut self, command: Command) -> Self {
        self.commands.push(command);
        self
    }

    /// The command this node itself answers with — the line that stops
    /// at the node runs it (`shell` runs `repl` this way).
    pub fn default_command(mut self, command: Command) -> Self {
        self.default_command = Some(command);
        self
    }

    /// A sub-app, mounted under this one. The child builder is taken
    /// unbuilt: only the root of a tree carries the `shell` group, the
    /// way only the root's `document()` mounts the services.
    pub fn include(mut self, child: Builder) -> Self {
        self.apps.push(child);
        self
    }

    /// A provider the graph may ask for: filed under `module:qualname`,
    /// its signature answered in the plan phase, its body in the run.
    pub fn provider(
        mut self,
        module: impl Into<String>,
        qualname: impl Into<String>,
        provider: Provider,
    ) -> Self {
        self.providers.push(Providered {
            module: module.into(),
            qualname: qualname.into(),
            provider,
        });
        self
    }

    /// Finish: the document with the hook chain composed and the `shell`
    /// service group mounted, and every body filed for the crossings.
    pub fn build(mut self) -> App {
        // Every app has shell (task-35): the service group Python mounts
        // on every root, appended after the author's own sub-apps. Its
        // bodies belong to the host that owns the session — the group's
        // IR is here so the document and the help it renders match.
        let archive: crate::agents::Archive = std::sync::Arc::new(std::sync::OnceLock::new());
        if self.kind == "app" {
            // The settings group mounts before the shell one, which is the
            // order the reference writes; the agent group sits between them.
            if let Some(settings) = self.settings.clone() {
                self.apps
                    .push(crate::settings::group(&self.name.clone(), &settings));
            }
            if let Some(agent) = self.agent.clone() {
                self.apps.push(crate::agents::group(&archive, &agent));
            }
            self.apps.push(shell(&self.name.clone()));
        }
        let version = self.version.take();
        let layout = self.layout;
        let root_path = vec![self.name.clone()];
        let mut bodies = HashMap::new();
        let mut converters = HashMap::new();
        let mut input_converters = HashMap::new();
        let settings = self.settings.clone();
        let agent = self.agent.clone();
        let mut node = self.node(
            &[],
            &[],
            &mut bodies,
            &mut converters,
            &mut input_converters,
            &root_path,
        );
        // The settings body is the root's own (task-95): a declared model is
        // what the document carries, and the null the reference writes stays
        // for a root that declared none.
        if node.settings.is_some() {
            node.settings = Some(settings.as_ref().map(crate::settings::Settings::to_ir));
        }
        // The agent surface is a declaration of the tree, and its errors are
        // the tree's (task-98): an exposed command that needs a required
        // secret, or two tools with one name, refuse the app at startup the
        // way `App.tree()` raises them in the reference. A tree that already
        // does not build keeps its own problems -- the reference raises those
        // before it ever reads the surface.
        if node.full.is_some()
            && let Some(agent) = &agent
        {
            let errors = narthex_core::agents::problems(&node, agent.policy());
            if !errors.is_empty() {
                node.full = None;
                node.problems = errors
                    .into_iter()
                    .map(|message| Problem {
                        kind: "problem".to_string(),
                        path: Vec::new(),
                        message,
                        file: None,
                        line: None,
                    })
                    .collect();
            }
        }
        // The agent group answers from the finished document: the walk is what
        // it projects, and it is only complete now.
        let document = Document {
            ir: model::IR_VERSION,
            node,
            defs: None,
        };
        let _ = archive.set(crate::agents::Surface {
            document: document.clone(),
            version: version.clone(),
        });
        App {
            document,
            bodies,
            converters,
            input_converters,
            version,
            layout,
            settings,
            agent,
        }
    }

    /// This node's IR, with the hooks of `inherited` composed into its
    /// own the way Python's `to_ir` does: before = parent's then own,
    /// after = own then parent's, the array listing before then after.
    fn node(
        self,
        inherited_before: &[Hook],
        inherited_after: &[Hook],
        bodies: &mut HashMap<String, Entry>,
        converters: &mut HashMap<String, Converter>,
        input_converters: &mut HashMap<(Vec<String>, String), Converter>,
        path: &[String],
    ) -> Node {
        let Builder {
            kind,
            name,
            help,
            version: _,
            layout: _,
            hooks,
            commands,
            default_command,
            apps,
            providers,
            renderers,
            converters: own_converters,
            settings: _,
            agent: _,
            mcp: self_mcp,
        } = self;

        for (type_name, converter) in own_converters {
            converters.entry(type_name).or_insert(converter);
        }

        let mut own_before: Vec<Hook> = Vec::new();
        let mut own_after: Vec<Hook> = Vec::new();
        for hooked in hooks {
            let key = format!(
                "{}:{}",
                hooked.hook.module.as_deref().unwrap_or_default(),
                hooked.hook.qualname.as_deref().unwrap_or_default()
            );
            bodies.insert(key, Entry::Function(hooked.body));
            if hooked.hook.when == "before" {
                own_before.push(hooked.hook);
            } else {
                own_after.push(hooked.hook);
            }
        }

        // The composed list: the parent's before hooks, this node's own
        // before, its own after, the parent's after — which is exactly
        // (before ++ after) with each side in the order it runs.
        let split = inherited_before.len() + own_before.len();
        let hooks: Vec<Hook> = inherited_before
            .iter()
            .cloned()
            .chain(own_before)
            .chain(own_after)
            .chain(inherited_after.iter().cloned())
            .collect();

        for provider in providers {
            let run = provider
                .provider
                .run
                .expect("a provider is registered with its body");
            bodies.insert(
                format!("{}:{}", provider.module, provider.qualname),
                Entry::Provider {
                    needs: provider.provider.needs,
                    run,
                },
            );
        }

        let mut mounts = Vec::with_capacity(commands.len());
        for command in commands {
            let mount = command.name.clone();
            let mut command_path = path.to_vec();
            command_path.push(mount.clone());
            register_input_converters(&command, &command_path, input_converters);
            mounts.push(Mount {
                kind: "command".to_string(),
                name: mount,
                command: descriptor(command, bodies),
            });
        }
        let own = default_command.map(|command| {
            register_input_converters(&command, path, input_converters);
            descriptor(command, bodies)
        });

        let mut children = Vec::with_capacity(apps.len());
        for child in apps {
            let mut child_path = path.to_vec();
            child_path.push(child.name.clone());
            children.push(child.node(
                &hooks[..split],
                &hooks[split..],
                bodies,
                converters,
                input_converters,
                &child_path,
            ));
        }

        // The registered renderers: each one's IR, and its body filed
        // under the names the crossing looks it up by.
        let mut declared: Vec<Renderer> = Vec::with_capacity(renderers.len());
        for registered in renderers {
            let key = format!(
                "{}:{}",
                registered.renderer.module.as_deref().unwrap_or_default(),
                registered.renderer.qualname.as_deref().unwrap_or_default()
            );
            bodies.insert(key, Entry::Function(registered.body));
            declared.push(registered.renderer);
        }

        // A service's node is a `group` with `mcp: false` and no settings
        // key; an author's app is an `app` with `mcp: null` and the null
        // settings body — the two shapes the reference writes.
        let group = kind == "group";
        Node {
            kind: kind.to_string(),
            name,
            full: Some(Full {
                help,
                mcp: self_mcp.or(if group { Some(false) } else { None }),
                hooks,
                renderers: declared,
                command: own,
                commands: mounts,
                apps: children,
            }),
            problems: Vec::new(),
            settings: if group { None } else { Some(None) },
        }
    }
}

/// File a parameter's own converter under the path the binder will use when
/// it asks the host to convert that input. The callback stays out of the IR.
fn register_input_converters(
    command: &Command,
    path: &[String],
    found: &mut HashMap<(Vec<String>, String), Converter>,
) {
    for param in &command.params {
        if let Some(converter) = &param.converter {
            found.insert((path.to_vec(), param.name.clone()), converter.clone());
        }
    }
}

/// The annotation a converter registry should ask about. Python strips a
/// single optional union before asking for a repeated input's item annotation,
/// then strips that item's own optional union; the Rust registry follows the
/// same order without changing the IR text.
fn conversion_name(type_text: &str, item: bool) -> String {
    ConversionType::parse(type_text)
        .map(|annotation| annotation.conversion_annotation(item).to_text())
        .unwrap_or_else(|_| type_text.to_string())
}

/// One command's IR, its body filed under the names it carries.
fn descriptor(command: Command, bodies: &mut HashMap<String, Entry>) -> Descriptor {
    let module = command.module;
    let qualname = command.qualname;
    let key = format!(
        "{}:{}",
        module.as_deref().unwrap_or_default(),
        qualname.as_deref().unwrap_or_default()
    );
    if let Some(body) = command.body {
        bodies.insert(key.clone(), Entry::Function(body));
    }
    if let Some(body) = command.hosted {
        bodies.insert(key.clone(), Entry::Hosted(body));
    }
    if command.session {
        bodies.insert(key, Entry::Session);
    }
    Descriptor {
        kind: "command".to_string(),
        name: command.name,
        summary: command.summary,
        description: command.description,
        returns: command.returns.unwrap_or(Return {
            kind: "return".to_string(),
            r#type: None,
            qualnames: Vec::new(),
        }),
        mcp: command.mcp,
        builtin: command.builtin,
        context: command.context,
        params: command.params.into_iter().map(input).collect(),
        depends: command.depends.into_iter().map(dependency).collect(),
        module,
        qualname,
        file: command.file,
        line: command.line,
        source: None,
        problems: Vec::new(),
    }
}

/// The descriptor data of a borrowed command, without taking its body.
pub(crate) fn command_ir_ref(command: &Command) -> Value {
    let declaration = Command {
        name: command.name.clone(),
        summary: command.summary.clone(),
        description: command.description.clone(),
        returns: command.returns.clone(),
        builtin: command.builtin,
        context: command.context,
        params: command.params.clone(),
        depends: command.depends.clone(),
        module: command.module.clone(),
        qualname: command.qualname.clone(),
        file: command.file.clone(),
        line: command.line,
        body: None,
        hosted: None,
        session: false,
        mcp: command.mcp,
    };
    let mut bodies = HashMap::new();
    descriptor(declaration, &mut bodies).to_value()
}

/// One input's IR: the shape every declared parameter takes.
fn input(param: Param) -> Input {
    Input {
        kind: "input".to_string(),
        name: param.name,
        r#type: param.r#type,
        positional: param.positional,
        flag: param.flag,
        required: param.required,
        default: param.default,
        choices: param.choices,
        help: param.help,
        prompt: param.prompt,
        secret: param.secret,
        env: param.env,
        declared: param.declared,
        variadic: param.variadic,
    }
}

/// The contract-1 data of one parameter declaration.
pub(crate) fn param_ir(param: Param) -> Value {
    input(param).to_value()
}

/// One dependency's IR: the provider, named by the provider.
fn dependency(depend: Depend) -> Dependency {
    Dependency {
        kind: "dependency".to_string(),
        name: depend.name,
        module: Some(depend.module),
        qualname: Some(depend.qualname),
        file: depend.file,
        line: depend.line,
        returns: depend.returns.unwrap_or(Return {
            kind: "return".to_string(),
            r#type: None,
            qualnames: Vec::new(),
        }),
        use_cache: depend.use_cache,
    }
}

/// One hook's IR: the names the crossing looks the body up by.
fn hook(module: &str, qualname: &str, when: &str, at: Option<(&str, u32)>) -> Hook {
    Hook {
        kind: "hook".to_string(),
        name: qualname.to_string(),
        module: Some(module.to_string()),
        qualname: Some(qualname.to_string()),
        file: at.map(|(file, _)| file.to_string()),
        line: at.map(|(_, line)| i64::from(line)),
        source: None,
        returns: Return {
            kind: "return".to_string(),
            r#type: None,
            qualnames: Vec::new(),
        },
        when: when.to_string(),
    }
}

/// One command: its description, its inputs, and the body that runs.
///
/// A command without a body is declared the same way — `.located` names
/// where the body lives for a host that owns it elsewhere. `.hosted` is the
/// Rust host answering itself with the streams in hand, and `.session` is the
/// one body that is a stream rather than a call: `<app> shell` (task-94).
#[derive(Default)]
pub struct Command {
    name: String,
    summary: String,
    description: String,
    returns: Option<Return>,
    builtin: bool,
    context: bool,
    params: Vec<Param>,
    depends: Vec<Depend>,
    module: Option<String>,
    qualname: Option<String>,
    file: Option<String>,
    line: Option<i64>,
    body: Option<Body>,
    hosted: Option<Hosted>,
    session: bool,
    /// Whether an agent may call this command: the author's own `mcp=`, which
    /// wins over the nearest group's (task-96).
    mcp: Option<bool>,
}

impl Command {
    /// A command the user types as `name`.
    pub fn new(name: impl Into<String>) -> Self {
        Command {
            name: name.into(),
            ..Command::default()
        }
    }

    /// Whether an agent may call this command: the author's own answer, which
    /// wins over the nearest group's (task-96). `false` keeps a command the
    /// group would otherwise expose out of the surface.
    pub fn mcp(mut self, exposed: bool) -> Self {
        self.mcp = Some(exposed);
        self
    }

    /// The one line under the command's name in help.
    pub fn summary(mut self, summary: impl Into<String>) -> Self {
        self.summary = summary.into();
        self
    }

    /// The paragraph under the summary: help's detail, the doc comment
    /// beyond its first line.
    pub fn description(mut self, description: impl Into<String>) -> Self {
        self.description = description.into();
        self
    }

    /// What the handler returns, as the IR spells it: the type name and
    /// the models it names. Absent is a handler that returns nothing.
    pub fn returns(mut self, r#type: impl Into<String>, qualnames: &[&str]) -> Self {
        self.returns = Some(Return {
            kind: "return".to_string(),
            r#type: Some(r#type.into()),
            qualnames: qualnames.iter().map(|name| (*name).to_string()).collect(),
        });
        self
    }

    /// A framework-owned command: the built-ins the services declare.
    pub fn builtin(mut self) -> Self {
        self.builtin = true;
        self
    }

    /// The handler takes the run's context as its first parameter — the
    /// `ctx` Python's reflector sees in the signature.
    pub fn context(mut self) -> Self {
        self.context = true;
        self
    }

    /// One input: an option, a positional, or a prompted field.
    pub fn param(mut self, param: Param) -> Self {
        self.params.push(param);
        self
    }

    /// One dependency: a provider the handler asks the container to
    /// build, named the way the IR names it — by the provider, not by
    /// the handler's parameter.
    pub fn depend(mut self, depend: Depend) -> Self {
        self.depends.push(depend);
        self
    }

    /// The body: filed under `module:qualname`, which is also what the
    /// IR records as where the command is defined.
    pub fn handler<F, Fut>(mut self, module: &str, qualname: &str, body: F) -> Self
    where
        F: Fn(Map<String, Value>) -> Fut + Send + Sync + 'static,
        Fut: Future<Output = Result<Value, Failure>> + Send + 'static,
    {
        self.module = Some(module.to_string());
        self.qualname = Some(qualname.to_string());
        self.body = Some(plain(body));
        self
    }

    /// The body of a command that writes: `plan.step(text, body)` runs the
    /// write in a real run and records `text` in a dry run, the way a
    /// handler taking `plan: Plan` does in Python. `plan.dry_run()` is
    /// `ctx.dry` for a body whose behaviour depends on it.
    pub fn handler_plan<F, Fut>(mut self, module: &str, qualname: &str, body: F) -> Self
    where
        F: Fn(Plan, Map<String, Value>) -> Fut + Send + Sync + 'static,
        Fut: Future<Output = Result<Value, Failure>> + Send + 'static,
    {
        self.module = Some(module.to_string());
        self.qualname = Some(qualname.to_string());
        self.body = Some(planned(body));
        self
    }

    /// The body this host files under the name the command already carries,
    /// when the body needs the streams: the reference's `ctx.console` and
    /// `ctx.host` (task-94).
    ///
    /// The declaration is untouched -- a service group's `module` and
    /// `qualname` are the reference's, because the manifest both faces write
    /// has to read the same -- and what changes is who answers the crossing.
    pub fn answered<F>(mut self, body: F) -> Self
    where
        F: for<'host> Fn(
                &'host dyn Host,
                Plan,
                Map<String, Value>,
            ) -> BoxFuture<'host, Result<Value, Failure>>
            + Send
            + Sync
            + 'static,
    {
        self.hosted = Some(Box::new(body));
        self
    }

    /// A command whose body is the host's own session: `<app> shell` reads
    /// its lines from the host's line source, so only the host can run it.
    pub fn runs_session(mut self) -> Self {
        self.session = true;
        self
    }

    /// Where a body lives without filing one here: the IR names it, the
    /// host that owns the callable answers the crossing.
    pub fn located(mut self, module: &str, qualname: &str) -> Self {
        self.module = Some(module.to_string());
        self.qualname = Some(qualname.to_string());
        self
    }

    /// Where the declaration is written: the document's `file` and `line`.
    ///
    /// The attribute macros supply `file!()` and `line!()` at the declaration's
    /// own span, so a Rust document names its source the way the Python
    /// reflector does (doc-19, task-97); a command spelled by hand passes them
    /// itself. Provenance locates a declaration for help and diagnostics, it
    /// does not change what the command does.
    pub fn declared_at(mut self, file: impl Into<String>, line: u32) -> Self {
        self.file = Some(file.into());
        self.line = Some(i64::from(line));
        self
    }
}

/// One input of a command: a flag, a positional, or a prompted field —
/// the three Python spells `Option`, `Argument` and `Field`.
#[derive(Clone)]
pub struct Param {
    name: String,
    positional: bool,
    flag: Option<String>,
    required: bool,
    default: Value,
    choices: Option<Vec<Value>>,
    help: Option<String>,
    prompt: Option<String>,
    secret: bool,
    env: Option<String>,
    declared: String,
    r#type: String,
    variadic: bool,
    /// An optional per-input converter; it is registration data, not IR.
    converter: Option<Converter>,
}

impl Param {
    /// An option: `--name` on the line, a default when nothing says
    /// otherwise, the environment consulted before the default.
    ///
    /// The flag is derived the way Python's engine derives it (task-73): the
    /// parameter is `as_draft` and the flag is `--as-draft`, because a flag
    /// is typed rather than spelled in the declaration. [`Param::flag`]
    /// overrides the derivation; both spellings parse either way.
    pub fn option(name: impl Into<String>) -> Self {
        let name = name.into();
        let flag = format!("--{}", name.replace('_', "-"));
        Param {
            flag: Some(flag),
            name,
            positional: false,
            required: false,
            default: Value::Null,
            choices: None,
            help: None,
            prompt: None,
            secret: false,
            env: None,
            declared: "Option".to_string(),
            r#type: "str".to_string(),
            variadic: false,
            converter: None,
        }
    }

    /// A positional: `<name>` in the order it is written, required
    /// unless a default says otherwise.
    pub fn argument(name: impl Into<String>) -> Self {
        Param {
            name: name.into(),
            positional: true,
            flag: None,
            required: true,
            default: Value::Null,
            choices: None,
            help: None,
            prompt: None,
            secret: false,
            env: None,
            declared: "Argument".to_string(),
            r#type: "str".to_string(),
            variadic: false,
            converter: None,
        }
    }

    /// A prompted field: required like a positional but written as a
    /// flag, asked for when the line does not supply it.
    pub fn field(name: impl Into<String>) -> Self {
        let name = name.into();
        Param {
            flag: Some(format!("--{name}")),
            name,
            positional: false,
            required: true,
            default: Value::Null,
            choices: None,
            help: None,
            prompt: None,
            secret: false,
            env: None,
            declared: "Field".to_string(),
            r#type: "str".to_string(),
            variadic: false,
            converter: None,
        }
    }

    /// The flag this input is written as; the default is `--name`.
    pub fn flag(mut self, flag: impl Into<String>) -> Self {
        self.flag = Some(flag.into());
        self
    }

    /// The type name as the IR spells it: `str`, `int`, `bool`,
    /// `str | None`, an enum's name.
    pub fn r#type(mut self, r#type: impl Into<String>) -> Self {
        self.r#type = r#type.into();
        self
    }

    /// Override conversion for this input only. The callback receives the
    /// raw token and returns the JSON representation used by the pipeline;
    /// it takes precedence over a type converter registered on the builder.
    pub fn convert<F>(mut self, convert: F) -> Self
    where
        F: Fn(&str) -> Result<Value, Failure> + Send + Sync + 'static,
    {
        self.converter = Some(Arc::new(convert));
        self
    }

    /// The value used when the line and the environment say nothing.
    pub fn default(mut self, default: impl Into<Value>) -> Self {
        self.default = default.into();
        self
    }

    /// The answers this input accepts, shown in help and enforced by
    /// the binder.
    pub fn choices(mut self, choices: impl IntoIterator<Item = impl Into<Value>>) -> Self {
        self.choices = Some(choices.into_iter().map(Into::into).collect());
        self
    }

    /// The line under the input in help.
    pub fn help(mut self, help: impl Into<String>) -> Self {
        self.help = Some(help.into());
        self
    }

    /// The prompt asked when the line supplies nothing.
    pub fn prompt(mut self, prompt: impl Into<String>) -> Self {
        self.prompt = Some(prompt.into());
        self
    }

    /// Never echo the answer, and never write the value anywhere.
    pub fn secret(mut self) -> Self {
        self.secret = true;
        self
    }

    /// The environment variable consulted before the default.
    pub fn env(mut self, env: impl Into<String>) -> Self {
        self.env = Some(env.into());
        self
    }

    /// Whether the input must be supplied: an option defaults to no, a
    /// positional and a field to yes.
    pub fn required(mut self, required: bool) -> Self {
        self.required = required;
        self
    }

    /// Every word left on the line is this input's, as Python's
    /// `list[str]` positional takes them.
    pub fn variadic(mut self) -> Self {
        self.variadic = true;
        self
    }

    /// The declaration the value was written with — `Option`, `Argument`
    /// or `Field` — as the reference's IR records it.
    pub fn declared(mut self, declared: impl Into<String>) -> Self {
        self.declared = declared.into();
        self
    }
}

/// One dependency of a command: a provider, named by the provider, with
/// the cache the slot asks for and the type the provider answers with.
#[derive(Clone, Default)]
pub struct Depend {
    name: String,
    module: String,
    qualname: String,
    returns: Option<Return>,
    use_cache: bool,
    /// Where the provider is declared (task-97): the file and line a macro
    /// expansion captured, or what a hand-built declaration supplied.
    file: Option<String>,
    line: Option<i64>,
}

impl Depend {
    /// A dependency on `module:qualname`, cached per invocation the way
    /// Python's `Depends(fn)` is.
    pub fn new(
        name: impl Into<String>,
        module: impl Into<String>,
        qualname: impl Into<String>,
    ) -> Self {
        Depend {
            name: name.into(),
            module: module.into(),
            qualname: qualname.into(),
            file: None,
            line: None,
            returns: None,
            use_cache: true,
        }
    }

    /// Where the provider is declared (task-97): the file and line the
    /// declaration is written at, which the IR carries beside the names. The
    /// attribute macros pass the provider's own span; a hand-built dependency
    /// passes what it knows.
    #[must_use]
    pub fn declared_at(mut self, file: impl Into<String>, line: u32) -> Self {
        self.file = Some(file.into());
        self.line = Some(i64::from(line));
        self
    }

    /// What the provider answers with: its type name and the models it
    /// names, as the IR records beside the reference.
    pub fn returns(mut self, r#type: impl Into<String>, qualnames: &[&str]) -> Self {
        self.returns = Some(Return {
            kind: "return".to_string(),
            r#type: Some(r#type.into()),
            qualnames: qualnames.iter().map(|name| (*name).to_string()).collect(),
        });
        self
    }

    /// A fresh instance every time the slot asks, as Python's
    /// `Depends(..., use_cache=False)`.
    pub fn fresh(mut self) -> Self {
        self.use_cache = false;
        self
    }
}

/// One provider: what its signature asks for (answered in the plan
/// phase), and the body that makes the value (the run phase).
#[derive(Default)]
pub struct Provider {
    needs: Vec<ProviderParam>,
    run: Option<Produces>,
}

impl Provider {
    /// A provider whose body answers `run`.
    pub fn new<F, Fut>(run: F) -> Self
    where
        F: Fn(Map<String, Value>) -> Fut + Send + Sync + 'static,
        Fut: Future<Output = Result<Provided, Failure>> + Send + 'static,
    {
        Provider {
            needs: Vec::new(),
            run: Some(Box::new(
                move |args: Map<String, Value>| -> BoxFuture<'static, Result<Provided, Failure>> {
                    Box::pin(run(args))
                },
            )),
        }
    }

    /// A parameter that is another provider, resolved through the graph
    /// before this body runs — `use_cache` as the caller asked.
    pub fn need(mut self, name: &str, module: &str, qualname: &str) -> Self {
        self.needs.push(ProviderParam {
            name: name.to_string(),
            need: ParamNeed::Value {
                function: Function::new(module, qualname, FunctionKind::Provider),
                use_cache: true,
            },
        });
        self
    }

    /// A parameter that is a fresh instance of another provider every
    /// time, as `Depends(..., use_cache=False)` on the parameter.
    pub fn need_fresh(mut self, name: &str, module: &str, qualname: &str) -> Self {
        self.needs.push(ProviderParam {
            name: name.to_string(),
            need: ParamNeed::Value {
                function: Function::new(module, qualname, FunctionKind::Provider),
                use_cache: false,
            },
        });
        self
    }

    /// A parameter the run's context fills in — `ctx`, crossing as
    /// `null` for the host to substitute.
    pub fn need_ctx(mut self, name: &str) -> Self {
        self.needs.push(ProviderParam {
            name: name.to_string(),
            need: ParamNeed::Ctx,
        });
        self
    }

    /// A parameter the run's plan fills in — `plan`, crossing as
    /// `null` for the host to substitute.
    pub fn need_plan(mut self, name: &str) -> Self {
        self.needs.push(ProviderParam {
            name: name.to_string(),
            need: ParamNeed::Plan,
        });
        self
    }
}

/// The `shell` service group every app has: the interactive session and the
/// completion scripts, declared as the reference declares them and mounted on
/// every root the way Python mounts the service.
///
/// The bodies are this host's own (task-94): [`crate::shell`] renders the
/// scripts from the same templates the Python service renders, and the
/// session reads its lines from the host's line source. The group is the one
/// place a Rust app serves a service instead of declaring it.
fn shell(app: &str) -> Builder {
    Builder {
        kind: "group",
        name: "shell".to_string(),
        help:
            "An interactive session, and the completion scripts for bash, zsh, fish and PowerShell."
                .to_string(),
        version: None,
        // A service group is never a root, so the layout is the default and
        // never read.
        layout: Layout::default(),
        hooks: Vec::new(),
        commands: crate::shell::command::commands(app),
        default_command: Some(crate::shell::command::repl()),
        agent: None,
        apps: Vec::new(),
        providers: Vec::new(),
        renderers: Vec::new(),
        converters: HashMap::new(),
        // A service group never declares settings of its own: the app that
        // mounts it owns the model.
        settings: None,
        mcp: None,
    }
}
