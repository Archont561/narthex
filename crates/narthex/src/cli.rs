//! The executable face (task-35): `run`, `run_with_args`, `run_with`, and the
//! native host.
//!
//! [`run`] is the process entry — a line from the environment, the
//! terminal's own streams, an [`ExitCode`] back — and [`run_with_args`] is
//! the same entry with an explicit argument vector. [`run_with`] is the
//! same pipeline when a caller holds the handles: the embedder's and the
//! test's entry, one pipeline between them (doc-30 §4 draws the feature
//! boundary here: everything in this module is behind `cli`, so a
//! `default-features = false` build carries the library surface and no
//! runner).
//!
//! The host is [`Native`]: the app's own bodies behind the three
//! crossings, over whatever streams a caller gives it. The Python host is
//! one host among those the core accepts — this is Rust's.

use std::collections::HashMap;
use std::io::{IsTerminal, Write};
use std::path::PathBuf;
use std::process::ExitCode;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};

use narthex_core::failures::Failure;
use narthex_core::host::{
    BoxFuture, Capabilities, Cx, Function, Host, LineSource, PromptKind, Provided, Provision,
    Provisioned, Question, Sink,
};
use narthex_core::ir::model::Input;
use narthex_core::pipeline::{self, Config, Executor, Report, ThreadExecutor};
use narthex_core::serde_json::{Map, Value};

use crate::app::{App, Application, Entry};

/// How a question is answered when a person can be asked: the answerer
/// a caller installs, else the process reads its own stdin.
type Answerer = Arc<dyn Fn(&Question) -> Result<Value, Failure> + Send + Sync>;

/// One command line: what to run, and the environment it may read
/// values from — the caller's half of a run, the host being the other.
pub struct Line<'a> {
    /// The words of the line, as the user typed them.
    pub argv: &'a [String],
    /// The environment: only non-empty variables count (doc-18 §6),
    /// which the binder enforces.
    pub env: &'a HashMap<String, String>,
}

/// Run this application on this process's line: `argv` from the
/// environment, the streams and terminal facts of the terminal itself,
/// and the status the run ended with as the process's own.
///
/// ```no_run
/// use std::process::ExitCode;
///
/// struct MyApp;
/// impl narthex::Application for MyApp {
///     fn app() -> narthex::App {
///         narthex::App::builder("myapp")
///             .command(
///                 narthex::Command::new("greet")
///                     .handler("myapp", "greet", |_| async { Ok(narthex::serde_json::json!("hi")) }),
///             )
///             .build()
///     }
/// }
///
/// fn main() -> ExitCode {
///     narthex::run::<MyApp>()
/// }
/// ```
pub fn run<A: Application>() -> ExitCode {
    let argv: Vec<String> = std::env::args_os()
        .skip(1)
        .map(|arg| arg.to_string_lossy().into_owned())
        .collect();
    run_with_args::<A>(&argv)
}

/// Run this application on an explicitly supplied argument vector.
///
/// This is the process-entry counterpart to [`run`] for callers that have
/// already assembled `argv`, such as a Cargo subcommand dispatcher. The
/// environment, streams, and terminal facts remain the process's own.
pub fn run_with_args<A: Application>(argv: &[String]) -> ExitCode {
    let app = A::app();
    let out = Stdout;
    let err = Stderr;
    let stdin = Stdin;
    let env: HashMap<String, String> = std::env::vars().collect();
    let host = Native::new(&app, &out, &err)
        .terminal()
        .input(&stdin)
        .environ(&env);
    let report = run_with(&host, &Line { argv, env: &env });
    // The taxonomy's statuses all fit a byte; a status outside the
    // range a process can exit with becomes the failure it stands for.
    ExitCode::from(u8::try_from(report.exit_code).unwrap_or(1))
}

/// One line against one app, on the caller's host: the pipeline the
/// process entry runs, driven here with the caller's streams, terminal
/// facts and answers. The `Report` is the exit status and the records —
/// what Python's `drive` answers with.
pub fn run_with(host: &Native<'_>, line: &Line<'_>) -> Report {
    // The `--set` map belongs to this line, not to the host: a session's next
    // line may carry its own, so it is settled before anything reads it
    // (task-95).
    host.set_overrides(narthex_core::argv::options_in(line.argv).overrides);
    // The first word the shell writes is the shell's, not a command's: `<app>
    // __complete <words...>` asks what a half-typed line completes to, and the
    // reference answers it before the document walk rather than as a command
    // (task-94). A completion is never a failure, so this always succeeds.
    if line.argv.first().map(String::as_str) == Some("__complete") {
        let code = crate::shell::complete::line(
            host,
            &host.app().document().node,
            line.argv.get(1..).unwrap_or(&[]),
        );
        return Report {
            exit_code: code,
            records: Vec::new(),
            failure: None,
        };
    }
    let config = Config {
        argv: line.argv,
        env: line.env,
        version: host.app.version(),
        layout: host.app.layout(),
    };
    ThreadExecutor.block_on(pipeline::run(host.app.document(), &config, host))
}

/// The providers a Rust binary answers itself, by having nothing to inject:
/// the shell service, the host, the settings model and the agent surface,
/// which the reference hands to a body as objects and this host hands to it
/// as streams and plain values (task-94, task-95, task-96).
const SERVICE_PROVIDERS: [&str; 4] = [
    "narthex.shell.service:get_shell",
    "narthex.runtime.context:get_host",
    "narthex.settings:get_settings",
    "narthex.agents.service:get_agent",
];

/// This process's own stdin as a session's line source: what a run that
/// brought no source of its own reads from.
struct Stdin;

impl LineSource for Stdin {
    fn read_line(&self, prompt: &str) -> Option<String> {
        use std::io::BufRead;

        if !prompt.is_empty() {
            let mut err = std::io::stderr();
            let _ = err.write_all(prompt.as_bytes());
            let _ = err.flush();
        }
        let mut line = String::new();
        match std::io::stdin().lock().read_line(&mut line) {
            Ok(0) | Err(_) => None,
            Ok(_) => Some(line.trim_end_matches(['\n', '\r']).to_string()),
        }
    }

    fn editing(&self) -> bool {
        std::io::stdin().is_terminal()
    }
}

/// The Rust-native host: the bodies an [`App`] registered, behind the
/// three crossings, over the streams and terminal facts a caller gives
/// it. Buffers for a test, the process's own stdio for [`run`].
pub struct Native<'a> {
    app: &'a App,
    stdout: &'a dyn Sink,
    stderr: &'a dyn Sink,
    caps: Capabilities,
    stdin: Option<&'a dyn LineSource>,
    env: Option<&'a HashMap<String, String>>,
    cwd: Option<PathBuf>,
    // The `--set` map of the run in progress: the settings stage's last layer,
    // written before the walk and read by the `config` bodies (task-95).
    overrides: Mutex<Map<String, Value>>,
    no_input: AtomicBool,
    no_color: AtomicBool,
    answer: Option<Answerer>,
    // `cliclack` owns the process terminal. Buffered and explicitly capped
    // hosts keep the line-oriented fallback and their caller-provided sinks.
    process_terminal: bool,
}

impl<'a> Native<'a> {
    /// A host over the caller's streams, with no terminal of its own:
    /// width 80, a pipe, and no one to ask until an answerer says so.
    pub fn new(app: &'a App, stdout: &'a dyn Sink, stderr: &'a dyn Sink) -> Self {
        Native {
            app,
            stdout,
            stderr,
            caps: Capabilities::default(),
            stdin: None,
            env: None,
            cwd: None,
            overrides: Mutex::new(Map::new()),
            no_input: AtomicBool::new(false),
            no_color: AtomicBool::new(false),
            answer: None,
            process_terminal: false,
        }
    }

    /// The terminal facts this run answers with — width, tty, colour,
    /// whether a person can be asked.
    pub fn caps(mut self, caps: Capabilities) -> Self {
        self.caps = caps;
        self
    }

    /// The app this host answers for.
    pub fn app(&self) -> &'a App {
        self.app
    }

    /// Where a session reads its lines: the input half of the same seam the
    /// sinks give the output half (task-94). Without one a host has no
    /// session, which is what every host but the process's own wants.
    pub fn input(mut self, source: &'a dyn LineSource) -> Self {
        self.stdin = Some(source);
        self
    }

    /// The environment this run reads values from: the caller's, which is the
    /// one the binder filled its inputs from. Without one the host answers
    /// with the process's own, which is what the process entry passes.
    /// The directory this run is about: where the settings search starts and
    /// what a config file beside it is named after (task-95). The process's own
    /// working directory when it is not given.
    pub fn cwd(mut self, cwd: impl Into<PathBuf>) -> Self {
        self.cwd = Some(cwd.into());
        self
    }

    /// The `--set` overrides of the run being made.
    fn set_overrides(&self, overrides: Map<String, Value>) {
        if let Ok(mut held) = self.overrides.lock() {
            *held = overrides;
        }
    }

    pub fn environ(mut self, env: &'a HashMap<String, String>) -> Self {
        self.env = Some(env);
        self
    }

    /// How a question is answered when one is asked: the scripted
    /// answers of a test, the callbacks of an embedder. Without an
    /// answerer the process reads a line of its own stdin.
    pub fn answer<F>(mut self, answer: F) -> Self
    where
        F: Fn(&Question) -> Result<Value, Failure> + Send + Sync + 'static,
    {
        self.answer = Some(Arc::new(answer));
        self
    }

    /// This process's terminal: the width `COLUMNS` names else 80 (the
    /// runtime layer takes no crate of its own, doc-32 §2), colour when
    /// stdout is a terminal that has not been told otherwise, and a
    /// person at stdin.
    pub fn terminal(mut self) -> Self {
        let width = std::env::var("COLUMNS")
            .ok()
            .and_then(|columns| columns.trim().parse::<usize>().ok())
            .filter(|width| *width > 0)
            .unwrap_or(80);
        let tty = std::io::stdout().is_terminal();
        let color = tty
            && std::env::var_os("NO_COLOR").is_none()
            && std::env::var("TERM").is_ok_and(|term| term != "dumb");
        self.process_terminal =
            std::io::stdin().is_terminal() && tty && std::io::stderr().is_terminal();
        self.caps = Capabilities {
            width,
            color,
            tty,
            unicode: true,
            interactive: std::io::stdin().is_terminal(),
            cancelled: false,
        };
        self
    }
}

impl Host for Native<'_> {
    fn stdout(&self) -> &dyn Sink {
        self.stdout
    }

    fn stderr(&self) -> &dyn Sink {
        self.stderr
    }

    fn stdin(&self) -> Option<&dyn LineSource> {
        self.stdin
    }

    fn environment(&self) -> HashMap<String, String> {
        self.env
            .cloned()
            .unwrap_or_else(|| std::env::vars().collect())
    }

    fn working_directory(&self) -> Option<PathBuf> {
        self.cwd.clone().or_else(|| std::env::current_dir().ok())
    }

    fn overrides(&self) -> Map<String, Value> {
        self.overrides
            .lock()
            .map(|held| held.clone())
            .unwrap_or_default()
    }

    fn settings_in_host(&self) -> bool {
        // The app declared a model and this host serves it: the `config` group's
        // bodies merge the layers themselves, so the core's refusal for a
        // document that carries settings does not apply (task-95).
        self.app.settings().is_some()
    }

    fn capabilities(&self) -> Capabilities {
        let mut caps = self.caps;
        caps.interactive = caps.interactive && !self.no_input.load(Ordering::SeqCst);
        caps.color = caps.color && !self.no_color.load(Ordering::SeqCst);
        caps
    }

    fn configure(&self, no_input: bool, no_color: bool) {
        self.no_input.store(no_input, Ordering::SeqCst);
        self.no_color.store(no_color, Ordering::SeqCst);
    }

    fn finish(&self) {
        self.stdout.flush();
        self.stderr.flush();
    }

    fn convert(
        &self,
        path: &[String],
        param: &Input,
        raw: &str,
        what: &str,
        item: bool,
    ) -> Result<Value, Failure> {
        self.app.convert(path, param, raw, what, item)
    }

    fn call(
        &self,
        function: &Function,
        args: Map<String, Value>,
        cx: &Cx<'_>,
    ) -> BoxFuture<'_, Result<Value, Failure>> {
        let key = function.key();
        let entry = self.app.entry(&key);
        // The invocation's plan, shared with every body the run crosses: a
        // body that writes puts its steps there, a hook reads `dry_run`.
        let plan = cx.plan.clone();
        Box::pin(async move {
            match entry {
                Some(Entry::Function(body)) => body(plan, args).await,
                // A body that needs this host's streams: `shell completions`,
                // `shell install`, `shell uninstall` (task-94).
                Some(Entry::Hosted(body)) => return body(self, plan, args).await,
                // The session: it reads its lines from the host's source and
                // runs each one through this same pipeline (task-94).
                Some(Entry::Session) => {
                    #[cfg(feature = "session")]
                    {
                        let env = self.environment();
                        crate::shell::session(self, &env);
                        Ok(Value::Null)
                    }
                    #[cfg(not(feature = "session"))]
                    {
                        Err(Failure::internal(
                            "shell needs the `session` feature of narthex".to_string(),
                        ))
                    }
                }
                Some(Entry::Provider { .. }) => Err(Failure::internal(format!(
                    "{key} is a provider, not a call"
                ))),
                None => Err(Failure::internal(format!("no body for {key}"))),
            }
        })
    }

    fn provide(
        &self,
        function: &Function,
        phase: Provision<'_>,
        _cx: &Cx<'_>,
    ) -> BoxFuture<'_, Result<Provisioned, Failure>> {
        let key = function.key();
        let entry = self.app.entry(&key);
        // `phase` borrows the caller's arguments; the future must outlive
        // this call alone, so only what the phase *says* crosses into it.
        let plan = matches!(phase, Provision::Plan);
        let arguments = match &phase {
            Provision::Run(arguments) => Some((*arguments).clone()),
            Provision::Plan => None,
        };
        Box::pin(async move {
            // A service the Rust host answers itself has nothing to inject:
            // the group's two providers resolve to nothing rather than fail
            // the run (task-94). The bodies read what they need from the host.
            if SERVICE_PROVIDERS.contains(&key.as_str()) {
                return Ok(if plan {
                    Provisioned::Needs(Vec::new())
                } else {
                    Provisioned::Ready(Provided {
                        value: Value::Null,
                        disposer: None,
                    })
                });
            }
            match entry {
                Some(Entry::Provider { needs, run }) => {
                    if plan {
                        return Ok(Provisioned::Needs(needs.clone()));
                    }
                    let arguments = arguments.unwrap_or_default();
                    Ok(Provisioned::Ready(run(arguments).await?))
                }
                Some(Entry::Function(_) | Entry::Hosted(_) | Entry::Session) => {
                    Err(Failure::internal(format!("{key} is not a provider")))
                }
                None => Err(Failure::internal(format!("no provider body for {key}"))),
            }
        })
    }

    fn ask(&self, question: Question, _cx: &Cx<'_>) -> BoxFuture<'_, Result<Value, Failure>> {
        let interactive = self.capabilities().interactive;
        let answer = self.answer.clone();
        Box::pin(async move {
            if !interactive {
                if let Some(default) = question.default {
                    return Ok(default);
                }
                // The usage error Python's `Interaction` raises for an
                // input nothing supplies and no one can be asked.
                return Err(Failure::usage(format!("missing {}", question.what)));
            }
            if let Some(answer) = answer {
                return answer(&question);
            }
            if self.process_terminal {
                return cliclack_answer(&question);
            }
            // The process's own prompt: say it on stderr, read one line.
            self.stderr
                .write(format!("{}: ", question.label).as_bytes());
            self.stderr.flush();
            let mut line = String::new();
            match std::io::stdin().read_line(&mut line) {
                // End of input with nothing to answer: the same
                // missing-input error an unaskable question gets.
                Ok(0) => Err(Failure::usage(format!("missing {}", question.what))),
                Ok(_) => Ok(convert(line.trim_end_matches(['\r', '\n']), &question)),
                Err(error) => Err(Failure::internal(format!("the prompt failed: {error}"))),
            }
        })
    }
}

/// Ask on the process terminal with the same prompt vocabulary as the core.
/// The terminal constructor opts in to this adapter; hosts with caller-owned
/// streams continue to use the line fallback below.
fn cliclack_answer(question: &Question) -> Result<Value, Failure> {
    match question.kind {
        PromptKind::Text => {
            let mut prompt = cliclack::input(&question.label);
            if let Some(default) = question.default.as_ref().map(display_value) {
                prompt = prompt.default_input(&default);
            }
            let answer = prompt
                .interact::<String>()
                .map_err(|error| prompt_error(question, error))?;
            Ok(Value::String(answer))
        }
        PromptKind::Password => {
            let mut prompt = cliclack::password(&question.label);
            if question.default.is_some() {
                prompt = prompt.allow_empty();
            }
            let answer = prompt
                .interact()
                .map_err(|error| prompt_error(question, error))?;
            if answer.is_empty()
                && let Some(default) = question.default.as_ref()
            {
                return Ok(default.clone());
            }
            Ok(Value::String(answer))
        }
        PromptKind::Confirm => {
            let mut prompt = cliclack::confirm(&question.label);
            if let Some(default) = question.default.as_ref().and_then(Value::as_bool) {
                prompt = prompt.initial_value(default);
            }
            let answer = prompt
                .interact()
                .map_err(|error| prompt_error(question, error))?;
            Ok(Value::Bool(answer))
        }
        PromptKind::Select => {
            let mut prompt = cliclack::select::<Value>(&question.label);
            for choice in &question.choices {
                prompt = prompt.item(choice.clone(), display_value(choice), "");
            }
            if let Some(default) = question
                .default
                .as_ref()
                .filter(|default| question.choices.contains(default))
            {
                prompt = prompt.initial_value(default.clone());
            }
            prompt
                .interact()
                .map_err(|error| prompt_error(question, error))
        }
        PromptKind::Checkbox => {
            let mut prompt = cliclack::multiselect::<Value>(&question.label);
            for choice in &question.choices {
                prompt = prompt.item(choice.clone(), display_value(choice), "");
            }
            if let Some(default) = question.default.as_ref().and_then(Value::as_array) {
                prompt = prompt.initial_values(default.clone());
            }
            let answer = prompt
                .interact()
                .map_err(|error| prompt_error(question, error))?;
            Ok(Value::Array(answer))
        }
        PromptKind::Lines => {
            let mut lines = Vec::new();
            loop {
                // An empty submission terminates the list, so the widget must
                // allow it even though the completed list is required.
                let mut prompt = cliclack::input(&question.label).required(false);
                let line = prompt
                    .interact::<String>()
                    .map_err(|error| prompt_error(question, error))?;
                if line.is_empty() {
                    break;
                }
                lines.push(convert(&line, question));
            }
            if lines.is_empty() {
                if let Some(default) = question.default.as_ref() {
                    return Ok(default.clone());
                }
                return Err(Failure::usage(format!("{} is required", question.what)));
            }
            Ok(Value::Array(lines))
        }
    }
}

fn display_value(value: &Value) -> String {
    match value {
        Value::String(text) => text.clone(),
        other => other.to_string(),
    }
}

fn prompt_error(question: &Question, error: std::io::Error) -> Failure {
    if error.kind() == std::io::ErrorKind::Interrupted {
        // Esc and Ctrl-C have the same no-answer result as EOF in the line
        // fallback, rather than becoming an internal host failure.
        Failure::usage(format!("missing {}", question.what))
    } else {
        Failure::internal(format!("the prompt failed: {error}"))
    }
}

/// One line of stdin as the answer a question asked for: a confirmation
/// reads yes, everything else crosses as the text it is.
fn convert(text: &str, question: &Question) -> Value {
    if question.r#type == "bool" {
        Value::Bool(matches!(
            text.trim().to_ascii_lowercase().as_str(),
            "y" | "yes" | "true" | "1"
        ))
    } else {
        Value::String(text.to_string())
    }
}

/// The process's stdout: where records and help are written.
struct Stdout;

impl Sink for Stdout {
    fn write(&self, bytes: &[u8]) {
        let mut out = std::io::stdout().lock();
        let _ = out.write_all(bytes);
    }

    fn flush(&self) {
        let _ = std::io::stdout().lock().flush();
    }
}

/// The process's stderr: where failures and prompts are written.
struct Stderr;

impl Sink for Stderr {
    fn write(&self, bytes: &[u8]) {
        let mut out = std::io::stderr().lock();
        let _ = out.write_all(bytes);
    }

    fn flush(&self) {
        let _ = std::io::stderr().lock().flush();
    }
}
