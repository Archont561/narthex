//! The pipeline runner (task-34): the fixture suite over a scripted host.
//!
//! Each case under `tests/fixtures/pipeline/cases.json` is a document, a
//! command line, a scripted host and the answer the reference engine
//! produced -- exit code, records, stdout, stderr and the trace of what
//! crossed. This runner replays the case through `pipeline::run` on a
//! mock host that runs the function scripts beside it, under the same
//! `module:qualname` keys, and compares every byte. The fixtures are
//! written by `tests/fixtures/pipeline_fixtures.py`, driven through
//! Python's own `engine.drive`; the freshness test is
//! `tools/tests/test_pipeline_fixtures.py`.

// The crossings answer in `Failure` by value, as the core does (see the
// same allow there).
#![allow(clippy::result_large_err)]

use std::collections::HashMap;
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::Arc;
use std::sync::Mutex;
use std::sync::atomic::{AtomicBool, Ordering};

use narthex_core::failures::Failure;
use narthex_core::host::{
    BoxFuture, BufferSink, Capabilities, Cx, Disposer, Function, FunctionKind, Host, ParamNeed,
    Provided, ProviderParam, Provision, Provisioned, Question, Sink,
};
use narthex_core::ir;
use narthex_core::pipeline::{self, Config, Executor, Report, ThreadExecutor};
use serde_json::Value;

/// The trace both sides compare: what the crossed functions logged, in order.
type Trace = Arc<Mutex<Vec<String>>>;

/// Diagnostic: the last failing case's whole outcome. The annotation
/// window keeps only the tail of the output, so the marker test below
/// replays it after everything else has printed.
static LAST_FAILURE: Mutex<String> = Mutex::new(String::new());

fn fixtures() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("tests")
        .join("fixtures")
}

/// One function's script: what it logs, and what it answers with.
#[derive(Debug, Clone, Default)]
struct Script {
    log: Vec<String>,
    returns: Option<Value>,
    error: Option<Failure>,
    params: Vec<ProviderParam>,
    value: Option<Value>,
    exit: Option<ExitScript>,
}

/// How a generator provider unwinds, scripted per branch: the log the
/// unwind writes, the failure it raises instead of the run's, or the
/// swallow that lets the run's failure stand.
#[derive(Debug, Clone, Default)]
struct ExitScript {
    on_error: Option<ExitBranch>,
    on_clean: Option<ExitBranch>,
}

/// One unwind branch. A branch *present* means the generator has a
/// handler around its yield: the run's failure is swallowed when the
/// branch raises nothing, replaced when it raises one. An absent branch
/// means the throw propagates out of the generator, and the run ends with
/// the failure it already had.
#[derive(Debug, Clone, Default)]
struct ExitBranch {
    log: Option<String>,
    error: Option<Failure>,
}

fn failure_of(value: &Value) -> Failure {
    let message = value.get("message").and_then(Value::as_str).unwrap_or("");
    let mut failure = match value
        .get("kind")
        .and_then(Value::as_str)
        .unwrap_or("internal")
    {
        "refused" => Failure::refused(message),
        "usage" => Failure::usage(message),
        "not_found" => Failure::not_found(message),
        "conflict" => Failure::conflict(message),
        _ => Failure::internal(message),
    };
    if let Some(hint) = value.get("hint").and_then(Value::as_str) {
        failure = failure.with_hint(hint);
    }
    failure
}

fn branch_of(value: Option<&Value>) -> Option<ExitBranch> {
    let value = value?;
    Some(ExitBranch {
        log: value.get("log").and_then(Value::as_str).map(str::to_owned),
        error: value
            .get("error")
            .filter(|error| !error.is_null())
            .map(failure_of),
    })
}

fn exit_of(value: Option<&Value>) -> Option<ExitScript> {
    let value = value?;
    Some(ExitScript {
        on_error: branch_of(value.get("on_error")),
        on_clean: branch_of(value.get("on_clean")),
    })
}

/// One provider reference, the way the fixtures spell it: the array
/// `[module, qualname, use_cache]`, cache on when the flag is absent.
fn reference_need(reference: &Value) -> ParamNeed {
    let reference = reference
        .as_array()
        .expect("a provider reference is an array");
    let module = reference
        .first()
        .and_then(Value::as_str)
        .expect("the provider's module")
        .to_owned();
    let qualname = reference
        .get(1)
        .and_then(Value::as_str)
        .expect("the provider's qualname")
        .to_owned();
    let use_cache = reference.get(2).and_then(Value::as_bool).unwrap_or(true);
    ParamNeed::Value {
        function: Function::new(module, qualname, FunctionKind::Provider),
        use_cache,
    }
}

fn param_of(value: &Value) -> ProviderParam {
    let name = value
        .get("name")
        .and_then(Value::as_str)
        .expect("the parameter's name")
        .to_owned();
    // The reference spells a value need `{"value": [module, qualname,
    // use_cache]}`; a bare array and the two non-value kinds ride along
    // for hosts that answer with the plainer spellings.
    let need = match value.get("need") {
        Some(Value::String(kind)) if kind == "ctx" => ParamNeed::Ctx,
        Some(Value::String(kind)) if kind == "plan" => ParamNeed::Plan,
        Some(Value::Object(object)) if object.contains_key("value") => {
            reference_need(object.get("value").expect("the value need"))
        }
        Some(reference @ Value::Array(_)) => reference_need(reference),
        other => panic!("a plan parameter names its need: {other:?}"),
    };
    ProviderParam { name, need }
}

fn script_of(value: &Value) -> Script {
    Script {
        log: value
            .get("log")
            .and_then(Value::as_array)
            .map(|lines| {
                lines
                    .iter()
                    .map(|line| line.as_str().expect("a log line").to_owned())
                    .collect()
            })
            .unwrap_or_default(),
        returns: value.get("returns").cloned(),
        error: value
            .get("error")
            .filter(|error| !error.is_null())
            .map(failure_of),
        params: value
            .get("params")
            .and_then(Value::as_array)
            .map(|params| params.iter().map(param_of).collect())
            .unwrap_or_default(),
        value: value.get("value").cloned(),
        exit: exit_of(value.get("exit")),
    }
}

/// The host the fixtures run on: scripted answers, scripted functions,
/// and one trace both sides compare.
struct MockHost {
    stdout: BufferSink,
    stderr: BufferSink,
    caps: Capabilities,
    no_input: AtomicBool,
    answers: Vec<(String, Value)>,
    functions: HashMap<String, Script>,
    trace: Trace,
}

impl MockHost {
    fn of(case: &Value) -> Self {
        let host = case.get("host").cloned().unwrap_or(Value::Null);
        let width = host.get("width").and_then(Value::as_u64).unwrap_or(80) as usize;
        let answers = host
            .get("answers")
            .and_then(Value::as_array)
            .map(|answers| {
                answers
                    .iter()
                    .map(|answer| {
                        (
                            answer
                                .get("label")
                                .and_then(Value::as_str)
                                .expect("the answer's label")
                                .to_owned(),
                            answer.get("value").cloned().unwrap_or(Value::Null),
                        )
                    })
                    .collect()
            })
            .unwrap_or_default();
        let functions = case
            .get("functions")
            .and_then(Value::as_object)
            .map(|functions| {
                functions
                    .iter()
                    .map(|(key, script)| (key.clone(), script_of(script)))
                    .collect()
            })
            .unwrap_or_default();
        Self {
            stdout: BufferSink::new(),
            stderr: BufferSink::new(),
            caps: Capabilities {
                width,
                color: false,
                tty: host.get("tty").and_then(Value::as_bool).unwrap_or(false),
                unicode: true,
                interactive: host
                    .get("interactive")
                    .and_then(Value::as_bool)
                    .unwrap_or(false),
                cancelled: false,
            },
            no_input: AtomicBool::new(false),
            answers,
            functions,
            trace: Arc::new(Mutex::new(Vec::new())),
        }
    }

    fn take_trace(&self) -> Vec<String> {
        std::mem::take(&mut *self.trace.lock().expect("the trace is not poisoned"))
    }
}

/// The unwind of one scripted generator, over the branch the run's own
/// failure selects (the `Disposer` contract in `host.rs`).
fn disposer_of(exit: ExitScript, trace: Trace) -> Disposer {
    Box::new(
        move |error: Option<Failure>| -> BoxFuture<'static, Result<(), Failure>> {
            Box::pin(async move {
                let push = |line: &str| {
                    trace
                        .lock()
                        .expect("the trace is not poisoned")
                        .push(line.to_owned());
                };
                match error {
                    // A clean run resumes the generator once; the fixtures
                    // never model a generator that yields again afterwards.
                    None => {
                        if let Some(log) = exit
                            .on_clean
                            .as_ref()
                            .and_then(|branch| branch.log.as_ref())
                        {
                            push(log);
                        }
                        Ok(())
                    }
                    Some(failure) => match exit.on_error {
                        // No branch: the throw propagates out of the
                        // generator, and the run ends with the failure it
                        // had -- the same failure, re-raised.
                        None => Err(failure),
                        Some(branch) => {
                            if let Some(log) = branch.log.as_ref() {
                                push(log);
                            }
                            match branch.error {
                                Some(replacement) => Err(replacement),
                                // The generator swallowed the failure (or
                                // ended after the log): the run's stands.
                                None => Ok(()),
                            }
                        }
                    },
                }
            })
        },
    )
}

impl Host for MockHost {
    fn stdout(&self) -> &dyn Sink {
        &self.stdout
    }

    fn stderr(&self) -> &dyn Sink {
        &self.stderr
    }

    fn capabilities(&self) -> Capabilities {
        let mut caps = self.caps;
        caps.interactive = caps.interactive && !self.no_input.load(Ordering::SeqCst);
        caps
    }

    fn configure(&self, no_input: bool, _no_color: bool) {
        self.no_input.store(no_input, Ordering::SeqCst);
    }

    fn finish(&self) {}

    fn call(
        &self,
        function: &Function,
        _args: serde_json::Map<String, Value>,
        _cx: &Cx<'_>,
    ) -> BoxFuture<'_, Result<Value, Failure>> {
        let key = function.key();
        let script = self.functions.get(&key).cloned();
        let trace = self.trace.clone();
        Box::pin(async move {
            let Some(script) = script else {
                return Err(Failure::internal(format!("no script for {key}")));
            };
            for line in &script.log {
                trace
                    .lock()
                    .expect("the trace is not poisoned")
                    .push(line.clone());
            }
            if let Some(error) = script.error {
                return Err(error);
            }
            Ok(script.returns.unwrap_or(Value::Null))
        })
    }

    fn provide(
        &self,
        function: &Function,
        phase: Provision<'_>,
        _cx: &Cx<'_>,
    ) -> BoxFuture<'_, Result<Provisioned, Failure>> {
        let key = function.key();
        let script = self.functions.get(&key).cloned();
        let trace = self.trace.clone();
        // `phase` borrows the caller's arguments; the future must outlive
        // this call alone, so only what the phase *says* crosses into it.
        let plan = matches!(phase, Provision::Plan);
        Box::pin(async move {
            let Some(script) = script else {
                return Err(Failure::internal(format!("no script for {key}")));
            };
            if plan {
                return Ok(Provisioned::Needs(script.params));
            }
            for line in &script.log {
                trace
                    .lock()
                    .expect("the trace is not poisoned")
                    .push(line.clone());
            }
            let disposer = script.exit.map(|exit| disposer_of(exit, trace.clone()));
            Ok(Provisioned::Ready(Provided {
                value: script.value.unwrap_or(Value::Null),
                disposer,
            }))
        })
    }

    fn ask(&self, question: Question, _cx: &Cx<'_>) -> BoxFuture<'_, Result<Value, Failure>> {
        let interactive = self.caps.interactive && !self.no_input.load(Ordering::SeqCst);
        let answers = self.answers.clone();
        let trace = self.trace.clone();
        Box::pin(async move {
            if !interactive {
                if let Some(default) = question.default {
                    return Ok(default);
                }
                return Err(Failure::usage(format!("missing {}", question.what)));
            }
            for (label, value) in answers {
                if label == question.label {
                    trace
                        .lock()
                        .expect("the trace is not poisoned")
                        .push(format!("ask {label}"));
                    return Ok(value);
                }
            }
            Err(Failure::internal(format!(
                "no scripted answer for {:?}",
                question.label
            )))
        })
    }
}

#[test]
fn every_pipeline_case_matches_the_reference() {
    let text = fs::read_to_string(fixtures().join("pipeline").join("cases.json"))
        .expect("the pipeline fixtures are there");
    let fixture: Value = serde_json::from_str(&text).expect("the fixtures parse");
    let cases = fixture
        .get("cases")
        .and_then(Value::as_array)
        .expect("a list of cases");
    assert!(!cases.is_empty(), "the pipeline fixtures are there");
    for case in cases {
        let name = case
            .get("name")
            .and_then(Value::as_str)
            .unwrap_or("<unnamed>");
        let manifest = serde_json::to_string(case.get("document").expect("the document"))
            .expect("the document serializes");
        let document = ir::read_document(&manifest)
            .unwrap_or_else(|error| panic!("{name}: the document reads: {error}"));
        let argv: Vec<String> = case
            .get("argv")
            .and_then(Value::as_array)
            .map(|argv| {
                argv.iter()
                    .map(|token| token.as_str().expect("a token").to_owned())
                    .collect()
            })
            .unwrap_or_default();
        let env: HashMap<String, String> = case
            .get("env")
            .and_then(Value::as_object)
            .map(|env| {
                env.iter()
                    .map(|(key, value)| {
                        (
                            key.clone(),
                            value.as_str().expect("an environment value").to_owned(),
                        )
                    })
                    .collect()
            })
            .unwrap_or_default();
        let version = case.get("version").and_then(Value::as_str);
        let host = MockHost::of(case);
        let report: Report = ThreadExecutor.block_on(pipeline::run(
            &document,
            &Config {
                argv: &argv,
                env: &env,
                version,
            },
            &host,
        ));
        let expected = case.get("expected").expect("the expectations");
        let trace = host.take_trace();
        let expected_trace: Vec<String> = expected
            .get("trace")
            .and_then(Value::as_array)
            .map(|lines| {
                lines
                    .iter()
                    .map(|line| line.as_str().expect("a trace line").to_owned())
                    .collect()
            })
            .unwrap_or_default();
        // Diagnostic: the annotation window keeps only the tail of the
        // output, so a passing case stays silent and the failing one
        // prints its whole outcome -- trace included -- beside the
        // assert's own message.
        let want_exit = expected
            .get("exit_code")
            .and_then(Value::as_i64)
            .unwrap_or(-1);
        let want_records = expected.get("records").cloned().unwrap_or(Value::Null);
        let want_stdout = expected.get("stdout").and_then(Value::as_str).unwrap_or("");
        let want_stderr = expected.get("stderr").and_then(Value::as_str).unwrap_or("");
        if i64::from(report.exit_code) != want_exit
            || serde_json::to_value(&report.records).expect("records serialize") != want_records
            || host.stdout.text() != want_stdout
            || host.stderr.text() != want_stderr
            || trace != expected_trace
        {
            let line = format!(
                "=== {name}: exit={} rec={:?} out={:?} err={:?} trace={trace:?} want={expected_trace:?}",
                report.exit_code,
                report.records,
                host.stdout.text(),
                host.stderr.text()
            );
            *LAST_FAILURE.lock().expect("the window is not poisoned") = line.clone();
            eprintln!("{line}");
        }
        assert_eq!(
            i64::from(report.exit_code),
            expected
                .get("exit_code")
                .and_then(Value::as_i64)
                .unwrap_or(-1),
            "{name}: exit code"
        );
        assert_eq!(
            serde_json::to_value(&report.records).expect("records serialize"),
            expected.get("records").cloned().unwrap_or(Value::Null),
            "{name}: records"
        );
        assert_eq!(
            host.stdout.text(),
            expected.get("stdout").and_then(Value::as_str).unwrap_or(""),
            "{name}: stdout"
        );
        assert_eq!(
            host.stderr.text(),
            expected.get("stderr").and_then(Value::as_str).unwrap_or(""),
            "{name}: stderr"
        );
        assert_eq!(trace, expected_trace, "{name}: trace");
    }
}

/// Diagnostic: the window reads only the output's tail, and the runner's
/// own panic lands there; with one test thread this marker runs straight
/// after it and replays the failing case's line as the last thing printed.
#[test]
fn the_window_carries_the_last_failure() {
    // Unconditional padding: the runner's panic -- whenever it fires,
    // before or after the mismatch record -- rides these lines up into
    // the window the gate keeps.
    for line in 0..8 {
        eprintln!("=== replay padding {line}");
    }
    let held = LAST_FAILURE.lock().expect("the window is not poisoned");
    if !held.is_empty() {
        eprintln!("=== replay: {held}");
    }
}
