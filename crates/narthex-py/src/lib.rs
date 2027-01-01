//! The PyO3 binding crate for narthex (decision-28).
//!
//! This is the Python host over the core's crossings (task-34): a Python
//! object with `call`, `provide` and `ask` -- the three body crossings of the
//! Host SPI -- driven by `pipeline::run`. Declaration metadata also crosses
//! through `default_factory(path, param_name)` without executing a body. The
//! protocol crosses as JSON text so neither side owes the other a value model:
//!
//! * `call(module, qualname, args_json) -> value_json`
//! * `provide(module, qualname, "plan", "{}") -> params_json`, then
//!   `provide(module, qualname, "run", args_json) ->
//!   {"value": value_json, "disposer": callable | None}`
//! * `disposer(error_json | None) -> error_json | None`: `None` back
//!   means the generator resumed cleanly (or swallowed the run's
//!   failure); an error object means raise that instead -- the same
//!   contract `host::Disposer` states, in Python's own terms.
//! * `ask(question_json) -> answer_json`
//!
//! Every crossing attaches to the interpreter for the duration of the
//! Python call (`Python::attach`), and `run` itself detaches while the
//! pipeline drives, so a crossing that failed to hold the GIL would show
//! up as a Python-side failure rather than a silent assumption --
//! `tests/gil.rs` asserts exactly that, from inside the Python methods.

// The crossings answer in `Failure` by value, as the core does (see the
// same allow there).
#![allow(clippy::result_large_err)]

use std::cell::OnceCell;
use std::collections::HashMap;
use std::future::Future;
use std::pin::Pin;
use std::sync::Arc;
use std::sync::Mutex;
use std::sync::OnceLock;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Duration;

use narthex_core::failures::Failure;
use narthex_core::host::{
    BoxFuture, BufferSink, Capabilities, Cx, Disposer, Function, Host, ParamNeed, Provided,
    ProviderParam, Provision, Provisioned, Question, Sink,
};
use narthex_core::ir;
use narthex_core::pipeline::{self, Config, Executor, Report, ThreadExecutor};
use narthex_core::serde_json::{self, Value, json};
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyModule};
use pyo3_async_runtimes::TaskLocals;
use pyo3_async_runtimes::generic;

// --------------------------------------------------------------- the runtime

/// The runtime this binding drives its futures on (task-93).
///
/// `pyo3-async-runtimes` builds a process-global multithreaded Tokio runtime on
/// first use and never shuts it down, so its workers outlive the last run. That
/// is what makes the interpreter's own shutdown racy: the worker that hands one
/// run's last result to asyncio is still inside a `PyGILState_Ensure`/`Release`
/// pair when the main thread -- woken by that same hand-over -- runs to the end
/// of the program. Python answers an attach that arrives during finalization by
/// ending the thread, and on Linux that unwind runs through the Rust frames
/// still on the worker's stack, where releasing a thread state the finalizing
/// interpreter no longer considers current is fatal:
///
/// ```text
/// Fatal Python error: PyGILState_Release: thread state 0x... must be current when releasing
/// ```
///
/// So the binding owns its runtime instead. [`handle`] builds it and keeps it,
/// every future the crossings spawn runs there, and [`shutdown_runtime`] -- the
/// `atexit` hook the first invocation registers -- takes it back and joins the
/// workers while Python is still usable, before there is anything to race.
struct BindingRuntime;

/// The runtime the binding owns, kept so the exit hook can take it back.
static RUNTIME: OnceLock<Mutex<Option<tokio::runtime::Runtime>>> = OnceLock::new();

/// The handle futures are spawned through; setting it builds the runtime.
static HANDLE: OnceLock<tokio::runtime::Handle> = OnceLock::new();

/// How long the exit hook waits for the workers to leave Python. Nothing here
/// blocks inside a worker, so the wait is normally over at once; the bound is
/// what keeps a misbehaving host from hanging the process at exit.
const SHUTDOWN_TIMEOUT: Duration = Duration::from_secs(5);

tokio::task_local! {
    /// One invocation's loop, for the futures spawned on [`BindingRuntime`].
    static TASK_LOCALS: OnceCell<TaskLocals>;
}

impl generic::Runtime for BindingRuntime {
    type JoinError = tokio::task::JoinError;
    type JoinHandle = tokio::task::JoinHandle<()>;

    fn spawn<F>(future: F) -> Self::JoinHandle
    where
        F: Future<Output = ()> + Send + 'static,
    {
        handle().spawn(future)
    }

    fn spawn_blocking<F>(work: F) -> Self::JoinHandle
    where
        F: FnOnce() + Send + 'static,
    {
        handle().spawn_blocking(work)
    }
}

impl generic::ContextExt for BindingRuntime {
    fn scope<F, R>(locals: TaskLocals, future: F) -> Pin<Box<dyn Future<Output = R> + Send>>
    where
        F: Future<Output = R> + Send + 'static,
    {
        let cell = OnceCell::new();
        cell.set(locals).expect("the task locals are set once");
        Box::pin(TASK_LOCALS.scope(cell, future))
    }

    fn get_task_locals() -> Option<TaskLocals> {
        TASK_LOCALS
            .try_with(|cell| cell.get().cloned())
            .unwrap_or_default()
    }
}

/// The handle futures are spawned through, building the runtime on first use.
fn handle() -> &'static tokio::runtime::Handle {
    HANDLE.get_or_init(|| {
        let mut builder = tokio::runtime::Builder::new_multi_thread();
        builder.enable_all().thread_name("narthex-native");
        let runtime = builder.build().expect("the binding's runtime builds");
        let handle = runtime.handle().clone();
        let slot = RUNTIME.get_or_init(|| Mutex::new(None));
        let mut slot = slot.lock().expect("the runtime slot is not poisoned");
        *slot = Some(runtime);
        handle
    })
}

/// Run `future` to completion on the binding's runtime while the caller's loop
/// runs, then answer with what it produced.
fn run_until_complete<T>(
    event_loop: Bound<'_, PyAny>,
    future: impl Future<Output = PyResult<T>> + Send + 'static,
) -> PyResult<T>
where
    T: Send + Sync + 'static,
{
    generic::run_until_complete::<BindingRuntime, _, T>(&event_loop, future)
}

/// The same for one awaitable handed back to a caller whose loop is already
/// running.
fn future_into_py_with_locals(
    py: Python<'_>,
    locals: TaskLocals,
    future: impl Future<Output = PyResult<Py<PyAny>>> + Send + 'static,
) -> PyResult<Py<PyAny>> {
    let awaitable =
        generic::future_into_py_with_locals::<BindingRuntime, _, _>(py, locals, future)?;
    Ok(awaitable.unbind())
}

/// Register the exit hook and build the runtime the invocation will use.
fn prepare_runtime(py: Python<'_>) -> PyResult<()> {
    static REGISTERED: AtomicBool = AtomicBool::new(false);
    handle();
    if REGISTERED.swap(true, Ordering::SeqCst) {
        return Ok(());
    }
    // The hook is the module's own function, so exit runs the same code a test
    // can call directly.
    let module = PyModule::import(py, "narthex_native")?;
    let hook = module.getattr("shutdown")?;
    PyModule::import(py, "atexit")?.call_method1("register", (hook,))?;
    Ok(())
}

/// Take the runtime out of its slot, if an invocation ever built one.
fn take_runtime() -> Option<tokio::runtime::Runtime> {
    let slot = RUNTIME.get()?;
    let mut guard = slot.lock().expect("the runtime slot is not poisoned");
    guard.take()
}

/// End the binding's runtime before the interpreter does: wait for the workers
/// to leave Python, then join them (task-93).
fn shutdown_runtime(py: Python<'_>) {
    static SHUT_DOWN: AtomicBool = AtomicBool::new(false);
    if SHUT_DOWN.swap(true, Ordering::SeqCst) {
        return;
    }
    let Some(runtime) = take_runtime() else {
        return;
    };
    // Without the GIL: a worker still finishing a crossing has to be able to
    // take it one last time, so the wait must not hold what that worker needs.
    py.detach(move || runtime.shutdown_timeout(SHUTDOWN_TIMEOUT));
}

/// The Python host object: a Python value with `call`, `provide` and
/// `ask` on it. The core never reaches inside it -- only across.
#[pyclass]
pub struct PyHost {
    inner: Py<PyAny>,
}

impl PyHost {
    /// Wrap the Python object that answers the crossings.
    pub fn new(inner: Py<PyAny>) -> Self {
        Self { inner }
    }

    /// The Python object the crossings call into.
    pub fn inner(&self) -> &Py<PyAny> {
        &self.inner
    }
}

#[pymethods]
impl PyHost {
    #[new]
    fn py_new(inner: Py<PyAny>) -> Self {
        Self::new(inner)
    }
}

/// The invocation's plan, shared with Python. The core owns the steps and
/// writes the dry-run record; a Python `plan:` parameter records into this
/// object, so the body and the pipeline see the same steps (doc-31 §3,
/// `host::Plan`).
#[pyclass]
pub struct PyPlan {
    plan: narthex_core::host::Plan,
}

#[pymethods]
impl PyPlan {
    /// Record one step the body declared.
    fn record(&self, text: &str) {
        self.plan.record(text);
    }

    /// The steps recorded so far, in declaration order.
    fn steps(&self) -> Vec<String> {
        self.plan.steps()
    }

    /// True under `--dry-run`.
    fn dry_run(&self) -> bool {
        self.plan.dry_run()
    }
}

/// What one crossing is told about the run: the owned half of `host::Cx`,
/// plus the root flags the pipeline parsed. Built before the future is
/// spawned, because a crossing's future cannot borrow the caller's `Cx`.
struct CxOwned {
    dry_run: bool,
    path: Vec<String>,
    caps: Capabilities,
    plan: narthex_core::host::Plan,
    options: narthex_core::argv::Options,
    origins: Vec<(String, String)>,
}

impl CxOwned {
    fn new(cx: &Cx<'_>, options: narthex_core::argv::Options) -> Self {
        Self {
            dry_run: cx.dry_run,
            path: cx.path.to_vec(),
            caps: cx.caps,
            plan: cx.plan.clone(),
            options,
            origins: cx.origins.clone(),
        }
    }
}

/// The crossing's context argument: the run's facts as a dict, with the plan
/// as the shared [`PyPlan`] object. `ctx` and `plan` themselves are Python's
/// to build; only these facts cross.
fn cx_dict(py: Python<'_>, cx: &CxOwned) -> PyResult<Py<PyAny>> {
    let dict = PyDict::new(py);
    dict.set_item("dry_run", cx.dry_run)?;
    dict.set_item("path", cx.path.clone())?;
    let caps = PyDict::new(py);
    caps.set_item("width", cx.caps.width)?;
    caps.set_item("color", cx.caps.color)?;
    caps.set_item("tty", cx.caps.tty)?;
    caps.set_item("unicode", cx.caps.unicode)?;
    caps.set_item("interactive", cx.caps.interactive)?;
    caps.set_item("cancelled", cx.caps.cancelled)?;
    dict.set_item("caps", caps)?;
    let options = PyDict::new(py);
    options.set_item("json", cx.options.json)?;
    options.set_item("table", cx.options.table)?;
    options.set_item("dry_run", cx.options.dry_run)?;
    options.set_item("no_input", cx.options.no_input)?;
    options.set_item("yes", cx.options.yes)?;
    options.set_item("debug", cx.options.debug)?;
    options.set_item("no_color", cx.options.no_color)?;
    options.set_item(
        "overrides",
        serde_json::to_string(&cx.options.overrides).unwrap_or_else(|_| "{}".to_owned()),
    )?;
    dict.set_item("options", options)?;
    let origin_list = pyo3::types::PyList::empty(py);
    for (name, source) in &cx.origins {
        let origin = PyDict::new(py);
        origin.set_item("name", name)?;
        origin.set_item("source", source)?;
        origin_list.append(origin)?;
    }
    dict.set_item("origins", origin_list)?;
    let plan = Py::new(
        py,
        PyPlan {
            plan: cx.plan.clone(),
        },
    )?;
    dict.set_item("plan", plan)?;
    Ok(dict.unbind().into_any())
}

/// A failure the Python side raised across the boundary: its `__narthex_failure__`
/// attribute is the failure as JSON, translated at the boundary by the host
/// (doc-31 §3.3) rather than reinterpreted here. Anything else is a foreign
/// exception: internal, labeled with its type.
fn failure_from_pyerr(py: Python<'_>, error: PyErr) -> Failure {
    let value = error.value(py);
    if let Ok(marker) = value.getattr("__narthex_failure__") {
        let encoded = PyModule::import(py, "json")
            .and_then(|json| json.getattr("dumps"))
            .and_then(|dumps| dumps.call1((marker,)))
            .and_then(|text| text.extract::<String>());
        if let Some(failure) = encoded
            .ok()
            .and_then(|encoded| serde_json::from_str::<Value>(&encoded).ok())
            .and_then(|parsed| failure_from_value(&parsed))
        {
            return failure;
        }
    }
    let type_name = value
        .get_type()
        .name()
        .map(|name| name.to_string())
        .unwrap_or_else(|_| "Exception".to_owned());
    let message = value
        .str()
        .map(|text| text.to_string_lossy().into_owned())
        .unwrap_or_else(|_| error.to_string());
    Failure::foreign(&type_name, message)
}

/// One failure as its JSON body, with the fields the text report needs
/// beyond `Failure::body` (`foreign`, `startup`, `cause`).
fn failure_from_value(value: &Value) -> Option<Failure> {
    let text = |key: &str| value.get(key).and_then(Value::as_str).map(str::to_owned);
    let failure = Failure {
        kind: text("kind").unwrap_or_else(|| "internal".to_owned()),
        code: text("code").unwrap_or_else(|| "NarthexError".to_owned()),
        message: text("message").unwrap_or_default(),
        exit_code: value.get("exit_code").and_then(Value::as_i64).unwrap_or(1) as i32,
        hint: text("hint"),
        cause: value
            .get("cause")
            .and_then(Value::as_array)
            .and_then(|pair| {
                Some((
                    pair.first()?.as_str()?.to_owned(),
                    pair.get(1)?.as_str()?.to_owned(),
                ))
            }),
        startup: value.get("startup").and_then(Value::as_array).map(|lines| {
            lines
                .iter()
                .filter_map(Value::as_str)
                .map(str::to_owned)
                .collect()
        }),
        foreign: value
            .get("foreign")
            .and_then(Value::as_bool)
            .unwrap_or(false),
        records: Vec::new(),
    };
    Some(failure)
}

/// The host as the pipeline sees it: the Python object plus the terminal
/// facts the core owns (its sinks and capabilities).
pub struct PyHandle {
    host: Py<PyHost>,
    stdout: BufferSink,
    stderr: BufferSink,
    report_sink: BufferSink,
    suppress_reports: AtomicBool,
    caps: Capabilities,
    no_input: AtomicBool,
    options: Mutex<narthex_core::argv::Options>,
    locals: Option<TaskLocals>,
}

impl PyHandle {
    /// A handle over `host` with the run's terminal facts.
    pub fn new(host: Py<PyHost>, caps: Capabilities) -> Self {
        Self::build(host, caps, None)
    }

    /// A handle whose Python awaitables use this invocation's asyncio loop.
    pub fn with_locals(host: Py<PyHost>, caps: Capabilities, locals: TaskLocals) -> Self {
        Self::build(host, caps, Some(locals))
    }

    fn build(host: Py<PyHost>, caps: Capabilities, locals: Option<TaskLocals>) -> Self {
        Self {
            host,
            stdout: BufferSink::new(),
            stderr: BufferSink::new(),
            report_sink: BufferSink::new(),
            suppress_reports: AtomicBool::new(false),
            caps,
            no_input: AtomicBool::new(false),
            options: Mutex::new(narthex_core::argv::Options::default()),
            locals,
        }
    }

    /// The root flags of the line being run, for the context argument of
    /// every crossing. Set from `run_document` before the pipeline starts.
    fn options(&self) -> narthex_core::argv::Options {
        self.options
            .lock()
            .expect("the options are not poisoned")
            .clone()
    }
}

/// What one run produced, as plain data (the pyfunction wraps it in a
/// dict; `tests/gil.rs` reads it directly).
pub struct RunOutcome {
    /// The process exit code the failure report asked for.
    pub exit_code: i32,
    /// The records, as one JSON array.
    pub records: String,
    /// Everything the run wrote to stdout.
    pub stdout: String,
    /// Everything the run wrote to stderr.
    pub stderr: String,
    /// The complete failure, when the run failed, as JSON.
    pub failure: Option<String>,
}

/// The complete failure shape understood by the Python host adapter.
fn failure_transport(failure: &Failure) -> Value {
    let mut value = failure.body();
    if let Some(object) = value.as_object_mut() {
        object.insert(
            "hint".to_string(),
            failure
                .hint
                .clone()
                .map(Value::String)
                .unwrap_or(Value::Null),
        );
        object.insert("foreign".to_string(), Value::Bool(failure.foreign));
        object.insert(
            "startup".to_string(),
            failure
                .startup
                .clone()
                .map(|lines| Value::Array(lines.into_iter().map(Value::String).collect()))
                .unwrap_or(Value::Null),
        );
        object.insert(
            "cause".to_string(),
            failure
                .cause
                .clone()
                .map(|(kind, message)| {
                    Value::Array(vec![Value::String(kind), Value::String(message)])
                })
                .unwrap_or(Value::Null),
        );
    }
    value
}

fn outcome_from_report(report: Report, host: &PyHandle) -> RunOutcome {
    let failure = report.failure.as_ref().map(|failure| {
        serde_json::to_string(&failure_transport(failure)).unwrap_or_else(|_| "null".to_owned())
    });
    RunOutcome {
        exit_code: report.exit_code,
        records: serde_json::to_string(&report.records).unwrap_or_else(|_| "[]".to_owned()),
        stdout: host.stdout.text(),
        stderr: host.stderr.text(),
        failure,
    }
}

/// Read the document and drive it through the core's pipeline on `host`.
///
/// The GIL is *not* held here: callers that come from Python detach
/// first, and every crossing attaches for its own Python call.
pub fn run_document(
    document: &str,
    argv: &[String],
    env: &HashMap<String, String>,
    version: Option<&str>,
    host: &PyHandle,
) -> Result<RunOutcome, Failure> {
    run_document_with_layout(
        document,
        argv,
        env,
        version,
        narthex_core::render::Layout::Rich,
        host,
    )
}

/// [`run_document`] with the layout the app draws with: the plain view or the
/// rich one (task-74). The Python entry passes the app's own output choice.
pub fn run_document_with_layout(
    document: &str,
    argv: &[String],
    env: &HashMap<String, String>,
    version: Option<&str>,
    layout: narthex_core::render::Layout,
    host: &PyHandle,
) -> Result<RunOutcome, Failure> {
    host.suppress_reports.store(false, Ordering::SeqCst);
    let document = ir::read_document(document)
        .map_err(|error| Failure::internal(format!("the document does not read: {error}")))?;
    *host.options.lock().expect("the options are not poisoned") =
        narthex_core::argv::options_in(argv);
    let config = Config {
        argv,
        env,
        version,
        layout,
    };
    let report: Report = ThreadExecutor.block_on(pipeline::run(&document, &config, host));
    Ok(outcome_from_report(report, host))
}

fn options_to_value(options: &narthex_core::argv::Options) -> Value {
    json!({
        "json": options.json,
        "table": options.table,
        "dry_run": options.dry_run,
        "no_input": options.no_input,
        "yes": options.yes,
        "debug": options.debug,
        "no_color": options.no_color,
        "overrides": options.overrides,
    })
}

fn options_from_value(value: &Value) -> Result<narthex_core::argv::Options, Failure> {
    let object = value
        .as_object()
        .ok_or_else(|| Failure::internal("the host's options are not an object"))?;
    Ok(narthex_core::argv::Options {
        json: object.get("json").and_then(Value::as_bool).unwrap_or(false),
        table: object
            .get("table")
            .and_then(Value::as_bool)
            .unwrap_or(false),
        dry_run: object
            .get("dry_run")
            .and_then(Value::as_bool)
            .unwrap_or(false),
        no_input: object
            .get("no_input")
            .and_then(Value::as_bool)
            .unwrap_or(false),
        yes: object.get("yes").and_then(Value::as_bool).unwrap_or(false),
        debug: object
            .get("debug")
            .and_then(Value::as_bool)
            .unwrap_or(false),
        no_color: object
            .get("no_color")
            .and_then(Value::as_bool)
            .unwrap_or(false),
        overrides: object
            .get("overrides")
            .and_then(Value::as_object)
            .cloned()
            .unwrap_or_default(),
    })
}

/// Drive an already converted value map through the native command pipeline.
// The bound entry's configuration stays explicit at its sole call site, just
// as it does for the Python `run` entry above.
#[allow(clippy::too_many_arguments)]
pub fn run_bound_document(
    document: &str,
    path: Vec<String>,
    values: Value,
    options: Value,
    env: &HashMap<String, String>,
    layout: narthex_core::render::Layout,
    report_failures: bool,
    host: &PyHandle,
) -> Result<RunOutcome, Failure> {
    host.suppress_reports
        .store(!report_failures, Ordering::SeqCst);
    let document = ir::read_document(document)
        .map_err(|error| Failure::internal(format!("the document does not read: {error}")))?;
    let values = values
        .as_object()
        .cloned()
        .ok_or_else(|| Failure::internal("the host's bound values are not an object"))?;
    let options = options_from_value(&options)?;
    *host.options.lock().expect("the options are not poisoned") = options.clone();
    let bound = narthex_core::argv::Bound {
        path,
        values,
        origins: Vec::new(),
        options,
    };
    let report = ThreadExecutor.block_on(pipeline::run_bound(&document, bound, env, layout, host));
    Ok(outcome_from_report(report, host))
}

/// Own one document run for the Tokio/asyncio bridge. The document, argv,
/// environment and handle live in the future, so no borrow of the pyfunction's
/// stack can escape into a Tokio worker.
async fn document_future(
    document: String,
    argv: Vec<String>,
    env: HashMap<String, String>,
    version: Option<String>,
    layout: narthex_core::render::Layout,
    host: Arc<PyHandle>,
) -> Result<RunOutcome, Failure> {
    host.suppress_reports.store(false, Ordering::SeqCst);
    let document = ir::read_document(&document)
        .map_err(|error| Failure::internal(format!("the document does not read: {error}")))?;
    *host.options.lock().expect("the options are not poisoned") =
        narthex_core::argv::options_in(&argv);
    let config = Config {
        argv: &argv,
        env: &env,
        version: version.as_deref(),
        layout,
    };
    let report = pipeline::run(&document, &config, host.as_ref()).await;
    Ok(outcome_from_report(report, host.as_ref()))
}

/// Own one already-bound run for the same bridge.
#[allow(clippy::too_many_arguments)]
async fn bound_future(
    document: String,
    path: Vec<String>,
    values: Value,
    options: Value,
    env: HashMap<String, String>,
    layout: narthex_core::render::Layout,
    report_failures: bool,
    host: Arc<PyHandle>,
) -> Result<RunOutcome, Failure> {
    host.suppress_reports
        .store(!report_failures, Ordering::SeqCst);
    let document = ir::read_document(&document)
        .map_err(|error| Failure::internal(format!("the document does not read: {error}")))?;
    let values = values
        .as_object()
        .cloned()
        .ok_or_else(|| Failure::internal("the host's bound values are not an object"))?;
    let options = options_from_value(&options)?;
    *host.options.lock().expect("the options are not poisoned") = options.clone();
    let bound = narthex_core::argv::Bound {
        path,
        values,
        origins: Vec::new(),
        options,
    };
    let report = pipeline::run_bound(&document, bound, &env, layout, host.as_ref()).await;
    Ok(outcome_from_report(report, host.as_ref()))
}

fn outcome_into_py(outcome: RunOutcome) -> PyResult<Py<PyAny>> {
    Python::attach(|py| {
        let dict = PyDict::new(py);
        dict.set_item("exit_code", outcome.exit_code)?;
        dict.set_item("records", outcome.records)?;
        dict.set_item("stdout", outcome.stdout)?;
        dict.set_item("stderr", outcome.stderr)?;
        dict.set_item("failure", outcome.failure)?;
        Ok(dict.unbind().into_any())
    })
}

async fn document_py_future(
    document: String,
    argv: Vec<String>,
    env: HashMap<String, String>,
    version: Option<String>,
    layout: narthex_core::render::Layout,
    host: Arc<PyHandle>,
) -> PyResult<Py<PyAny>> {
    let outcome = document_future(document, argv, env, version, layout, host)
        .await
        .map_err(|failure| pyo3::exceptions::PyRuntimeError::new_err(failure.text_error()))?;
    outcome_into_py(outcome)
}

#[allow(clippy::too_many_arguments)]
async fn bound_py_future(
    document: String,
    path: Vec<String>,
    values: Value,
    options: Value,
    env: HashMap<String, String>,
    layout: narthex_core::render::Layout,
    report_failures: bool,
    host: Arc<PyHandle>,
) -> PyResult<Py<PyAny>> {
    let outcome = bound_future(
        document,
        path,
        values,
        options,
        env,
        layout,
        report_failures,
        host,
    )
    .await
    .map_err(|failure| pyo3::exceptions::PyRuntimeError::new_err(failure.text_error()))?;
    outcome_into_py(outcome)
}

/// Inspect a line without applying environment/default precedence or running
/// a command.  The returned values may contain the private converted-input
/// tokens; the Python adapter decodes them before exposing the record.
pub fn inspect_document(
    document: &str,
    argv: &[String],
    host: &PyHandle,
) -> Result<Value, Failure> {
    let document = ir::read_document(document)
        .map_err(|error| Failure::internal(format!("the document does not read: {error}")))?;
    *host.options.lock().expect("the options are not poisoned") =
        narthex_core::argv::options_in(argv);
    match narthex_core::argv::inspect_with(&document.node, argv, |path, param, raw, what, item| {
        host.convert(path, param, raw, what, item)
    })? {
        narthex_core::argv::Inspection::Help { path, asked } => Ok(json!({
            "outcome": "help",
            "path": path,
            "asked": asked,
        })),
        narthex_core::argv::Inspection::Run {
            path,
            values,
            options,
        } => Ok(json!({
            "outcome": "run",
            "path": path,
            "values": values,
            "options": options_to_value(&options),
        })),
    }
}

/// One crossing: attach to the interpreter, call the Python method, and
/// turn what comes back (or what it raised) into the core's shapes.
fn attached<R>(
    host: &Py<PyHost>,
    run: impl FnOnce(Python<'_>, &Py<PyAny>) -> PyResult<R>,
) -> Result<R, Failure> {
    Python::attach(|py| {
        run(py, host.borrow(py).inner()).map_err(|error| failure_from_pyerr(py, error))
    })
}

/// Call a Python host method and keep its result owned until the crossing's
/// future can await it. In particular, do not return a `Bound` tied to the
/// GIL guard: the resulting future may be polled on a Tokio worker.
fn attached_value(
    host: &Py<PyHost>,
    run: impl FnOnce(Python<'_>, &Py<PyAny>) -> PyResult<Py<PyAny>>,
) -> Result<Py<PyAny>, Failure> {
    Python::attach(|py| {
        run(py, host.borrow(py).inner()).map_err(|error| failure_from_pyerr(py, error))
    })
}

/// The disposer is a Python callable rather than a `PyHost`; use the same
/// owned-result rule for it.
fn attached_object_value(
    object: &Py<PyAny>,
    run: impl FnOnce(Python<'_>, &Bound<'_, PyAny>) -> PyResult<Py<PyAny>>,
) -> Result<Py<PyAny>, Failure> {
    Python::attach(|py| run(py, object.bind(py)).map_err(|error| failure_from_pyerr(py, error)))
}

/// Resolve one Python crossing answer. Plain values stay immediate; an
/// awaitable is scheduled on the loop captured by this invocation and awaited
/// without holding the GIL across the await point.
async fn resolve_python(
    locals: Option<TaskLocals>,
    value: Py<PyAny>,
) -> Result<Py<PyAny>, Failure> {
    let awaitable = Python::attach(|py| {
        let inspect = PyModule::import(py, "inspect")?;
        inspect
            .getattr("isawaitable")?
            .call1((value.bind(py),))?
            .is_truthy()
    })
    .map_err(|error| Python::attach(|py| failure_from_pyerr(py, error)))?;
    if !awaitable {
        return Ok(value);
    }
    let Some(locals) = locals else {
        return Err(Failure::internal(
            "a Python awaitable crossed without an asyncio event loop",
        ));
    };
    let future = Python::attach(|py| {
        pyo3_async_runtimes::into_future_with_locals(&locals, value.into_bound(py))
    })
    .map_err(|error| Python::attach(|py| failure_from_pyerr(py, error)))?;
    future
        .await
        .map_err(|error| Python::attach(|py| failure_from_pyerr(py, error)))
}

/// The plan answer: the parameter list the provider's signature asks for,
/// in the shape `host::ParamNeed` states (`"ctx"`, `"plan"`, or
/// `[module, qualname, use_cache]`).
/// One provider reference: `[module, qualname, use_cache]`, cache on
/// when the flag is absent.
fn provider_need(reference: &Value) -> Result<ParamNeed, Failure> {
    let reference = reference
        .as_array()
        .ok_or_else(|| Failure::internal("a provider reference is an array"))?;
    let module = reference
        .first()
        .and_then(Value::as_str)
        .ok_or_else(|| Failure::internal("a provider reference has no module"))?
        .to_owned();
    let qualname = reference
        .get(1)
        .and_then(Value::as_str)
        .ok_or_else(|| Failure::internal("a provider reference has no qualname"))?
        .to_owned();
    let use_cache = reference.get(2).and_then(Value::as_bool).unwrap_or(true);
    Ok(ParamNeed::Value {
        function: Function::new(module, qualname, narthex_core::host::FunctionKind::Provider),
        use_cache,
    })
}

fn plan_of(text: &str) -> Result<Vec<ProviderParam>, Failure> {
    let value: Value = serde_json::from_str(text)
        .map_err(|error| Failure::internal(format!("the host's plan is not JSON: {error}")))?;
    let entries = value
        .as_array()
        .ok_or_else(|| Failure::internal("the host's plan is not an array"))?;
    entries
        .iter()
        .map(|entry| {
            let name = entry
                .get("name")
                .and_then(Value::as_str)
                .ok_or_else(|| Failure::internal("a plan parameter has no name"))?
                .to_owned();
            // The reference spells a value need `{"value": [module,
            // qualname, use_cache]}`; a bare array and the two non-value
            // kinds ride along for plainer spellings.
            let need = match entry.get("need") {
                Some(Value::String(kind)) if kind == "ctx" => ParamNeed::Ctx,
                Some(Value::String(kind)) if kind == "plan" => ParamNeed::Plan,
                Some(Value::Object(object)) if object.contains_key("value") => {
                    provider_need(object.get("value").expect("the value need"))?
                }
                Some(reference @ Value::Array(_)) => provider_need(reference)?,
                other => {
                    return Err(Failure::internal(format!(
                        "a plan parameter names its need: {other:?}"
                    )));
                }
            };
            Ok(ProviderParam { name, need })
        })
        .collect()
}

/// The failure a disposer raised instead of the run's: its body, read
/// back into the core's failure kinds.
fn failure_of(text: &str) -> Failure {
    let value: Value = match serde_json::from_str(text) {
        Ok(value) => value,
        Err(error) => {
            return Failure::internal(format!("the host's failure is not JSON: {error}"));
        }
    };
    let message = value.get("message").and_then(Value::as_str).unwrap_or("");
    let mut failure = match value
        .get("kind")
        .and_then(Value::as_str)
        .unwrap_or("internal")
    {
        "usage" => Failure::usage(message),
        "refused" => Failure::refused(message),
        "not_found" => Failure::not_found(message),
        "conflict" => Failure::conflict(message),
        _ => Failure::internal(message),
    };
    if let Some(hint) = value.get("hint").and_then(Value::as_str) {
        failure = failure.with_hint(hint);
    }
    failure
}

/// The question as JSON the Python side reads: the prompt's label, how to
/// ask it, what the input is named, and the rest of `host::Question`.
fn question_json(question: &Question) -> String {
    json!({
        "label": question.label,
        "kind": match question.kind {
            narthex_core::host::PromptKind::Text => "text",
            narthex_core::host::PromptKind::Password => "password",
            narthex_core::host::PromptKind::Confirm => "confirm",
            narthex_core::host::PromptKind::Select => "select",
            narthex_core::host::PromptKind::Checkbox => "checkbox",
            narthex_core::host::PromptKind::Lines => "lines",
        },
        "what": question.what,
        "choices": question.choices,
        "default": question.default,
        "type": question.r#type,
        "secret": question.secret,
    })
    .to_string()
}

/// The unwind of a generator provider, over the Python disposer: the
/// run's failure (if any) crosses as its body, and what comes back is
/// either nothing (resumed, or swallowed) or the failure to raise.
fn disposer_of(object: Py<PyAny>, locals: Option<TaskLocals>) -> Disposer {
    Box::new(
        move |error: Option<Failure>| -> BoxFuture<'static, Result<(), Failure>> {
            let locals = locals.clone();
            Box::pin(async move {
                let argument = error.as_ref().map(|failure| {
                    serde_json::to_string(&failure.body()).unwrap_or_else(|_| "{}".to_owned())
                });
                let value = attached_object_value(&object, |_, object| {
                    object.call1((argument,)).map(|value| value.unbind())
                })?;
                let value = resolve_python(locals, value).await?;
                let raised: Option<String> = Python::attach(|py| {
                    value
                        .extract(py)
                        .map_err(|error| failure_from_pyerr(py, error))
                })?;
                match raised {
                    None => Ok(()),
                    Some(text) => Err(failure_of(&text)),
                }
            })
        },
    )
}

impl Host for PyHandle {
    fn default_factory(
        &self,
        path: &[String],
        param: &narthex_core::ir::model::Input,
    ) -> Result<Option<Function>, Failure> {
        let path = path.to_vec();
        let param_name = param.name.clone();
        let identity: Option<String> = attached(&self.host, |py, inner| {
            // Scripted hosts predate declaration metadata and implement only
            // the three body crossings. Their default is no factory.
            if !inner.bind(py).hasattr("default_factory")? {
                return Ok(None);
            }
            inner
                .call_method1(py, "default_factory", (path, param_name))?
                .extract(py)
        })?;
        Ok(identity.map(|identity| {
            Function::new(
                "__narthex_default_factory__",
                identity,
                narthex_core::host::FunctionKind::Provider,
            )
        }))
    }

    fn convert(
        &self,
        path: &[String],
        param: &narthex_core::ir::model::Input,
        raw: &str,
        what: &str,
        item: bool,
    ) -> Result<Value, Failure> {
        // A host with only the original body crossings keeps the core's
        // built-in conversion rather than being required to grow a method.
        if !attached(&self.host, |py, inner| inner.bind(py).hasattr("convert"))? {
            return narthex_core::host::convert_input(param, raw, what, item);
        }
        let path = path.to_vec();
        let param = json!({
            "name": param.name,
            "type": param.r#type,
            "flag": param.flag,
            "positional": param.positional,
        })
        .to_string();
        let raw = raw.to_owned();
        let what = what.to_owned();
        let answer: String = attached(&self.host, |py, inner| {
            inner
                .call_method1(py, "convert", (path, param, raw, what, item))?
                .extract(py)
        })?;
        serde_json::from_str(&answer).map_err(|error| {
            Failure::internal(format!("the host's converted value is not JSON: {error}"))
        })
    }

    fn stdout(&self) -> &dyn Sink {
        &self.stdout
    }

    fn stderr(&self) -> &dyn Sink {
        if self.suppress_reports.load(Ordering::SeqCst) {
            &self.report_sink
        } else {
            &self.stderr
        }
    }

    fn capabilities(&self) -> Capabilities {
        let mut caps = self.caps;
        caps.interactive = caps.interactive && !self.no_input.load(Ordering::SeqCst);
        caps
    }

    fn configure(&self, no_input: bool, no_color: bool) {
        self.no_input.store(no_input, Ordering::SeqCst);
        // The root switches belong to the Python host's terminal as well as
        // to the core's capabilities; a host without the method is a scripted
        // host, for which there is nothing to configure.
        let _ = Python::attach(|py| {
            let binding = self.host.borrow(py);
            let inner = binding.inner().bind(py);
            if inner.hasattr("configure").unwrap_or(false) {
                inner
                    .call_method1("configure", (no_input, no_color))
                    .map(|_| ())
            } else {
                Ok::<(), PyErr>(())
            }
        });
    }

    fn finish(&self) {
        let _ = Python::attach(|py| {
            let binding = self.host.borrow(py);
            let inner = binding.inner().bind(py);
            if inner.hasattr("finish").unwrap_or(false) {
                inner.call_method0("finish").map(|_| ())
            } else {
                Ok::<(), PyErr>(())
            }
        });
    }

    fn settings_in_host(&self) -> bool {
        // The Python Host builds the invocation and loads the settings model
        // in it before the first body crosses (doc-31 §4).
        true
    }

    fn view(&self, value: &Value, cx: &Cx<'_>) -> BoxFuture<'_, Result<Option<String>, Failure>> {
        let host = &self.host;
        let locals = self.locals.clone();
        let value_json = serde_json::to_string(value).unwrap_or_else(|_| "null".to_owned());
        let cx = CxOwned::new(cx, self.options());
        Box::pin(async move {
            let value = attached_value(host, |py, inner| {
                let context = cx_dict(py, &cx)?;
                inner.call_method1(py, "view", (value_json, context))
            })?;
            let value = resolve_python(locals, value).await?;
            let answer: String = Python::attach(|py| {
                value
                    .extract(py)
                    .map_err(|error| failure_from_pyerr(py, error))
            })?;
            Ok(Some(answer))
        })
    }

    fn help(
        &self,
        path: &[String],
        asked: bool,
        cx: &Cx<'_>,
    ) -> BoxFuture<'_, Result<Option<String>, Failure>> {
        let host = &self.host;
        let locals = self.locals.clone();
        let path = path.to_vec();
        let cx = CxOwned::new(cx, self.options());
        Box::pin(async move {
            let value = attached_value(host, |py, inner| {
                let context = cx_dict(py, &cx)?;
                inner.call_method1(py, "help", (path, asked, context))
            })?;
            let value = resolve_python(locals, value).await?;
            let answer: Option<String> = Python::attach(|py| {
                value
                    .extract(py)
                    .map_err(|error| failure_from_pyerr(py, error))
            })?;
            Ok(answer)
        })
    }

    fn call(
        &self,
        function: &Function,
        args: serde_json::Map<String, Value>,
        cx: &Cx<'_>,
    ) -> BoxFuture<'_, Result<Value, Failure>> {
        let host = &self.host;
        let locals = self.locals.clone();
        let module = function.module.clone();
        let qualname = function.qualname.clone();
        let args_json =
            serde_json::to_string(&Value::Object(args)).unwrap_or_else(|_| "{}".to_owned());
        let cx = CxOwned::new(cx, self.options());
        Box::pin(async move {
            let value = attached_value(host, |py, inner| {
                let context = cx_dict(py, &cx)?;
                inner.call_method1(py, "call", (&module, &qualname, &args_json, context))
            })?;
            let value = resolve_python(locals, value).await?;
            let answer: String = Python::attach(|py| {
                value
                    .extract(py)
                    .map_err(|error| failure_from_pyerr(py, error))
            })?;
            serde_json::from_str(&answer).map_err(|error| {
                Failure::internal(format!("the host's call answer is not JSON: {error}"))
            })
        })
    }

    fn provide(
        &self,
        function: &Function,
        phase: Provision<'_>,
        cx: &Cx<'_>,
    ) -> BoxFuture<'_, Result<Provisioned, Failure>> {
        let host = &self.host;
        let locals = self.locals.clone();
        let module = function.module.clone();
        let qualname = function.qualname.clone();
        // `phase` borrows the caller's arguments; the future must outlive
        // this call alone, so the arguments cross into it by value.
        let run_args = match &phase {
            Provision::Run(args) => Some((*args).clone()),
            Provision::Plan => None,
        };
        let cx = CxOwned::new(cx, self.options());
        Box::pin(async move {
            let Some(args) = run_args else {
                let value = attached_value(host, |py, inner| {
                    let context = cx_dict(py, &cx)?;
                    inner.call_method1(py, "provide", (&module, &qualname, "plan", "{}", context))
                })?;
                let value = resolve_python(locals, value).await?;
                let answer: String = Python::attach(|py| {
                    value
                        .extract(py)
                        .map_err(|error| failure_from_pyerr(py, error))
                })?;
                return Ok(Provisioned::Needs(plan_of(&answer)?));
            };
            let args_json =
                serde_json::to_string(&Value::Object(args)).unwrap_or_else(|_| "{}".to_owned());
            // The run answer is a dict — `{"value": ..., "disposer": ...}`
            // — so its fields come off the mapping, not out of a tuple.
            // The value is Python's object, not JSON text: serialize it
            // with the reference's own `json.dumps` before it crosses.
            let value = attached_value(host, |py, inner| {
                let context = cx_dict(py, &cx)?;
                inner.call_method1(
                    py,
                    "provide",
                    (&module, &qualname, "run", &args_json, context),
                )
            })?;
            let value = resolve_python(locals.clone(), value).await?;
            let (value_json, disposer): (String, Option<Py<PyAny>>) = Python::attach(|py| {
                let answer = value.bind(py);
                let dumps = PyModule::import(py, "json")?.getattr("dumps")?;
                let value: String = dumps.call1((answer.get_item("value")?,))?.extract()?;
                let disposer = answer
                    .get_item("disposer")?
                    .extract::<Option<Py<PyAny>>>()?;
                Ok((value, disposer))
            })
            .map_err(|error| Python::attach(|py| failure_from_pyerr(py, error)))?;
            let value: Value = serde_json::from_str(&value_json).map_err(|error| {
                Failure::internal(format!("the host's value is not JSON: {error}"))
            })?;
            Ok(Provisioned::Ready(Provided {
                value,
                disposer: disposer.map(|object| disposer_of(object, locals)),
            }))
        })
    }

    fn ask(&self, question: Question, cx: &Cx<'_>) -> BoxFuture<'_, Result<Value, Failure>> {
        let host = &self.host;
        let locals = self.locals.clone();
        let question = question_json(&question);
        let cx = CxOwned::new(cx, self.options());
        Box::pin(async move {
            let value = attached_value(host, |py, inner| {
                let context = cx_dict(py, &cx)?;
                inner.call_method1(py, "ask", (question.as_str(), context))
            })?;
            let value = resolve_python(locals, value).await?;
            let answer: String = Python::attach(|py| {
                value
                    .extract(py)
                    .map_err(|error| failure_from_pyerr(py, error))
            })?;
            serde_json::from_str(&answer).map_err(|error| {
                Failure::internal(format!("the host's answer is not JSON: {error}"))
            })
        })
    }
}

#[pyo3::pymodule]
mod narthex_native {
    use std::collections::HashMap;
    use std::sync::Arc;

    use narthex_core::host::Capabilities;
    use narthex_core::ir;
    use narthex_core::serde_json::{self, Value, json};
    use pyo3::prelude::*;
    use pyo3_async_runtimes::TaskLocals;

    use super::{
        PyHandle, bound_py_future, document_py_future, future_into_py_with_locals,
        inspect_document, prepare_runtime, run_until_complete,
    };
    use narthex_core::argv::cursor as native_cursor;

    enum LoopMode {
        Sync,
        Async,
    }

    struct NativeLoop {
        event_loop: Py<PyAny>,
        locals: TaskLocals,
        mode: LoopMode,
        owned: bool,
    }

    /// Select the loop for one invocation. A running loop on this thread makes
    /// the entry return an awaitable; otherwise the entry drives a loop to
    /// completion and answers with the outcome dictionary.
    fn native_loop(py: Python<'_>, event_loop: Option<Py<PyAny>>) -> PyResult<NativeLoop> {
        // Every invocation goes through here, so this is where the binding's
        // own runtime is built and its exit hook registered (task-93).
        prepare_runtime(py)?;
        let asyncio = PyModule::import(py, "asyncio")?;
        let running = match asyncio.getattr("get_running_loop")?.call0() {
            Ok(loop_) => Some(loop_.unbind()),
            Err(error) if error.is_instance_of::<pyo3::exceptions::PyRuntimeError>(py) => None,
            Err(error) => return Err(error),
        };
        let (event_loop, owned) = match event_loop {
            Some(event_loop) => (event_loop, false),
            None => match running.as_ref().map(|loop_| loop_.clone_ref(py)) {
                Some(event_loop) => (event_loop, false),
                None => (asyncio.call_method0("new_event_loop")?.unbind(), true),
            },
        };
        let running_here = running
            .as_ref()
            .is_some_and(|running| event_loop.bind(py).as_ptr() == running.bind(py).as_ptr());
        let is_running = event_loop
            .bind(py)
            .call_method0("is_running")?
            .is_truthy()?;
        if is_running && !running_here {
            return Err(pyo3::exceptions::PyRuntimeError::new_err(
                "the native invocation's event loop is running on another thread",
            ));
        }
        if !is_running && running.is_some() {
            return Err(pyo3::exceptions::PyRuntimeError::new_err(
                "a native invocation cannot run a second loop inside a running event loop",
            ));
        }
        let locals = TaskLocals::new(event_loop.bind(py).clone()).copy_context(py)?;
        Ok(NativeLoop {
            event_loop,
            locals,
            mode: if running_here {
                LoopMode::Async
            } else {
                LoopMode::Sync
            },
            owned,
        })
    }

    /// Drain and close a loop created by this binding rather than by its
    /// caller. The Python adapter does this for its own entries; direct users
    /// of `run`/`run_bound` get the same guarantee here.
    fn close_owned_loop(event_loop: &Bound<'_, PyAny>) -> PyResult<()> {
        let py = event_loop.py();
        let result = (|| -> PyResult<()> {
            let asyncio = PyModule::import(py, "asyncio")?;
            loop {
                let tasks = asyncio.getattr("all_tasks")?.call1((event_loop,))?;
                let mut pending = Vec::new();
                for task in tasks.try_iter()? {
                    let task = task?.unbind();
                    if !task.bind(py).call_method0("done")?.is_truthy()? {
                        pending.push(task);
                    }
                }
                if pending.is_empty() {
                    break;
                }
                for task in &pending {
                    task.call_method0(py, "cancel")?;
                }
                let args = pyo3::types::PyTuple::new(py, pending)?;
                let kwargs = pyo3::types::PyDict::new(py);
                kwargs.set_item("return_exceptions", true)?;
                let gathered = asyncio.getattr("gather")?.call(args, Some(&kwargs))?;
                event_loop.call_method1("run_until_complete", (gathered,))?;
            }
            let shutdown = event_loop.call_method0("shutdown_asyncgens")?;
            event_loop.call_method1("run_until_complete", (shutdown,))?;
            if event_loop.hasattr("shutdown_default_executor")? {
                let shutdown = event_loop.call_method0("shutdown_default_executor")?;
                event_loop.call_method1("run_until_complete", (shutdown,))?;
            }
            Ok(())
        })();
        let closed = event_loop.call_method0("close");
        match result {
            Err(error) => Err(error),
            Ok(()) => closed.map(|_| ()),
        }
    }

    /// `PyHost` is declared at the crate root so the Rust side can name
    /// it; re-exporting it here is what registers the class with the
    /// module, where Python looks for it.
    #[pymodule_export]
    use super::PyHost;

    /// The shared plan of one run, for a Python `plan:` parameter.
    #[pymodule_export]
    use super::PyPlan;

    /// Shut the binding's runtime down before the interpreter finalizes.
    ///
    /// The first invocation registers this with `atexit`; calling it again is a
    /// no-op, and it is the same function that runs at exit, so a test can hold
    /// what exit does (task-93).
    #[pyfunction]
    fn shutdown(py: Python<'_>) {
        super::shutdown_runtime(py);
    }

    /// Run one document against a Python host, detached from the GIL so
    /// the crossings take it back for each Python call.
    #[pyfunction]
    #[pyo3(signature = (document, argv, *, env = None, version = None, host, width = 80, tty = false, interactive = false, color = false, unicode = true, layout = None, event_loop = None))]
    // The Python entry takes the run's whole configuration: document and
    // line, environment, version, host, terminal. The count is the API's
    // to have -- doc-13's `run(ir, argv, host)` with its keywords.
    #[allow(clippy::too_many_arguments)]
    fn run(
        py: Python<'_>,
        document: String,
        argv: Vec<String>,
        env: Option<HashMap<String, String>>,
        version: Option<String>,
        host: Bound<'_, PyHost>,
        width: usize,
        tty: bool,
        interactive: bool,
        color: bool,
        unicode: bool,
        layout: Option<String>,
        event_loop: Option<Py<PyAny>>,
    ) -> PyResult<Py<PyAny>> {
        let layout = match layout.as_deref() {
            None | Some("rich") => narthex_core::render::Layout::Rich,
            Some("plain") => narthex_core::render::Layout::Plain,
            Some(other) => {
                return Err(pyo3::exceptions::PyValueError::new_err(format!(
                    "unknown layout {other:?}: choose \"plain\" or \"rich\""
                )));
            }
        };
        let NativeLoop {
            event_loop,
            locals,
            mode,
            owned,
        } = native_loop(py, event_loop)?;
        let handle = Arc::new(PyHandle::with_locals(
            host.unbind(),
            Capabilities {
                width,
                color,
                tty,
                unicode,
                interactive,
                cancelled: false,
            },
            locals.clone(),
        ));
        let future = document_py_future(
            document,
            argv,
            env.unwrap_or_default(),
            version,
            layout,
            handle,
        );
        match mode {
            LoopMode::Async => future_into_py_with_locals(py, locals, future),
            LoopMode::Sync => {
                let outcome = run_until_complete(event_loop.bind(py).clone(), future);
                let cleanup = if owned {
                    close_owned_loop(event_loop.bind(py))
                } else {
                    Ok(())
                };
                match (outcome, cleanup) {
                    (Ok(outcome), Ok(())) => Ok(outcome),
                    (Err(error), _) => Err(error),
                    (Ok(_), Err(error)) => Err(error),
                }
            }
        }
    }

    /// Run one command with values that its caller has already converted.
    #[pyfunction]
    #[pyo3(signature = (document, path, values, options, *, env = None, host, width = 80, tty = false, interactive = false, color = false, unicode = true, layout = None, report_failures = true, event_loop = None))]
    #[allow(clippy::too_many_arguments)]
    fn run_bound(
        py: Python<'_>,
        document: String,
        path: Vec<String>,
        values: String,
        options: String,
        env: Option<HashMap<String, String>>,
        host: Bound<'_, PyHost>,
        width: usize,
        tty: bool,
        interactive: bool,
        color: bool,
        unicode: bool,
        layout: Option<String>,
        report_failures: bool,
        event_loop: Option<Py<PyAny>>,
    ) -> PyResult<Py<PyAny>> {
        let layout = match layout.as_deref() {
            None | Some("rich") => narthex_core::render::Layout::Rich,
            Some("plain") => narthex_core::render::Layout::Plain,
            Some(other) => {
                return Err(pyo3::exceptions::PyValueError::new_err(format!(
                    "unknown layout {other:?}: choose \"plain\" or \"rich\""
                )));
            }
        };
        let values: Value = serde_json::from_str(&values)
            .map_err(|error| pyo3::exceptions::PyValueError::new_err(error.to_string()))?;
        let options: Value = serde_json::from_str(&options)
            .map_err(|error| pyo3::exceptions::PyValueError::new_err(error.to_string()))?;
        let NativeLoop {
            event_loop,
            locals,
            mode,
            owned,
        } = native_loop(py, event_loop)?;
        let handle = Arc::new(PyHandle::with_locals(
            host.unbind(),
            Capabilities {
                width,
                color,
                tty,
                unicode,
                interactive,
                cancelled: false,
            },
            locals.clone(),
        ));
        let future = bound_py_future(
            document,
            path,
            values,
            options,
            env.unwrap_or_default(),
            layout,
            report_failures,
            handle,
        );
        match mode {
            LoopMode::Async => future_into_py_with_locals(py, locals, future),
            LoopMode::Sync => {
                let outcome = run_until_complete(event_loop.bind(py).clone(), future);
                let cleanup = if owned {
                    close_owned_loop(event_loop.bind(py))
                } else {
                    Ok(())
                };
                match (outcome, cleanup) {
                    (Ok(outcome), Ok(())) => Ok(outcome),
                    (Err(error), _) => Err(error),
                    (Ok(_), Err(error)) => Err(error),
                }
            }
        }
    }

    /// The native completion cursor and the root options of the same line.
    #[pyfunction]
    #[pyo3(signature = (document, argv))]
    fn cursor(_py: Python<'_>, document: String, argv: Vec<String>) -> PyResult<String> {
        let document = ir::read_document(&document)
            .map_err(|error| pyo3::exceptions::PyValueError::new_err(error.to_string()))?;
        let at = native_cursor(&document.node, &argv);
        let options = narthex_core::argv::options_in(&argv);
        let value = json!({
            "kind": at.kind.as_str(),
            "path": at.path,
            "prefix": at.prefix,
            "input": at.input,
            "flag": at.flag,
            "options": super::options_to_value(&options),
        });
        serde_json::to_string(&value)
            .map_err(|error| pyo3::exceptions::PyRuntimeError::new_err(error.to_string()))
    }

    /// Inspect argv without running a command.  The answer is JSON text so
    /// callers can decode it with their own codecs; failures use the same
    /// transport shape as a run outcome.
    #[pyfunction]
    #[pyo3(signature = (document, argv, *, host))]
    fn inspect(
        py: Python<'_>,
        document: String,
        argv: Vec<String>,
        host: Bound<'_, PyHost>,
    ) -> PyResult<String> {
        let handle = PyHandle::new(
            host.unbind(),
            Capabilities {
                width: 80,
                color: false,
                tty: false,
                unicode: true,
                interactive: false,
                cancelled: false,
            },
        );
        let answer = py.detach(|| inspect_document(&document, &argv, &handle));
        let value = match answer {
            Ok(value) => value,
            Err(failure) => json!({
                "outcome": "refuse",
                "failure": super::failure_transport(&failure),
            }),
        };
        serde_json::to_string(&value)
            .map_err(|error| pyo3::exceptions::PyRuntimeError::new_err(error.to_string()))
    }

    /// The extension's own version, read through the core crate.
    #[pyfunction]
    fn version() -> String {
        narthex_core::core_version().to_string()
    }
}

#[cfg(test)]
mod tests {
    #[test]
    fn the_manifest_version_is_the_workspace_version() {
        assert_eq!(env!("CARGO_PKG_VERSION"), "0.2.0");
    }

    #[test]
    fn the_binding_reads_the_version_through_the_core() {
        assert_eq!(narthex_core::core_version(), env!("CARGO_PKG_VERSION"));
    }
}
