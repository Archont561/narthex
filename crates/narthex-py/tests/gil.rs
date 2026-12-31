//! AC#1 (task-34): every crossing holds the GIL for the duration of the
//! Python call.
//!
//! The run here starts from a Python host object whose `call`, `provide`
//! and `ask` each assert `PyGILState_Check()` from *inside* the Python
//! method -- and the pipeline is driven with the GIL **released**
//! (`py.detach`), so the only way those assertions can hold is that each
//! crossing attached to the interpreter around its own call. Two
//! fixture documents carry the crossings: one prompt (ask + call), one
//! dependency graph (plan + run for four providers, then the call), with
//! the second provider resolved twice -- the cache hit must not cross a
//! second time.

use std::collections::HashMap;
use std::fs;
use std::path::Path;
use std::sync::Mutex;

use narthex_core::host::Capabilities;
use narthex_core::serde_json::{self, Value};
use narthex_native::{PyHandle, PyHost, run_document};
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyString};

// CPython's GIL probe, declared here because pyo3's `ffi` keeps it in
// the `cpython` module that `not(Py_LIMITED_API)` gates -- and this
// crate builds with abi3. The symbol itself is on the stable ABI, and
// `auto-initialize` links the interpreter the test runs against.
unsafe extern "C" {
    fn PyGILState_Check() -> std::os::raw::c_int;
}

/// The assertion every Python method in this test makes: the GIL is held
/// for the duration of the call.
fn holds_the_gil() {
    let held = unsafe { PyGILState_Check() };
    assert_eq!(
        held, 1,
        "every crossing must hold the GIL for the duration of the Python call"
    );
}

/// The Python host: records what crossed, in order, and answers with the
/// shapes the pipeline expects.
#[pyclass]
#[derive(Default)]
struct Probe {
    crossings: Mutex<Vec<String>>,
}

#[pymethods]
impl Probe {
    fn call(
        &self,
        module: &str,
        qualname: &str,
        _args: &str,
        _cx: &Bound<PyAny>,
    ) -> PyResult<String> {
        holds_the_gil();
        self.crossings
            .lock()
            .expect("the probe is not poisoned")
            .push(format!("call {module}:{qualname}"));
        Ok("\"ok\"".to_owned())
    }

    fn provide(
        &self,
        py: Python<'_>,
        module: &str,
        qualname: &str,
        phase: &str,
        _args: &str,
        _cx: &Bound<PyAny>,
    ) -> PyResult<Py<PyAny>> {
        holds_the_gil();
        let key = format!("{module}:{qualname}");
        self.crossings
            .lock()
            .expect("the probe is not poisoned")
            .push(format!("provide {phase} {key}"));
        match phase {
            "plan" => {
                // The plans the fixture scripts give each provider:
                // only get_chained takes a dependency, on the shared one.
                let plan = match key.as_str() {
                    "pipeline_fixtures:get_chained" => {
                        r#"[{"name":"shared","need":["pipeline_fixtures","get_shared",true]}]"#
                    }
                    "pipeline_fixtures:get_shared"
                    | "pipeline_fixtures:get_one"
                    | "pipeline_fixtures:get_two" => "[]",
                    other => panic!("an unexpected plan for {other}"),
                };
                Ok(PyString::new(py, plan).unbind().into_any())
            }
            "run" => {
                let answer = PyDict::new(py);
                answer.set_item("value", "v")?;
                answer.set_item("disposer", py.None())?;
                Ok(answer.unbind().into_any())
            }
            other => panic!("an unexpected provide phase {other}"),
        }
    }

    fn ask(&self, _question: &str, _cx: &Bound<PyAny>) -> PyResult<String> {
        holds_the_gil();
        self.crossings
            .lock()
            .expect("the probe is not poisoned")
            .push("ask".to_owned());
        Ok("\"acme\"".to_owned())
    }
}

/// One fixture case: the document to run and its command line.
fn fixture_case(name: &str) -> (String, Vec<String>) {
    let path = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("..")
        .join("narthex-core")
        .join("tests")
        .join("fixtures")
        .join("pipeline")
        .join("cases.json");
    let text = fs::read_to_string(path).expect("the pipeline fixtures are there");
    let fixture: Value = serde_json::from_str(&text).expect("the fixtures parse");
    let case = fixture
        .get("cases")
        .and_then(Value::as_array)
        .expect("a list of cases")
        .iter()
        .find(|case| case.get("name") == Some(&Value::String(name.to_owned())))
        .unwrap_or_else(|| panic!("the fixture case {name} is there"));
    let document = serde_json::to_string(case.get("document").expect("the document"))
        .expect("the document serializes");
    let argv = case
        .get("argv")
        .and_then(Value::as_array)
        .expect("a command line")
        .iter()
        .map(|token| token.as_str().expect("a token").to_owned())
        .collect();
    (document, argv)
}

/// What crossed, in order, for each case.
fn crossings_of(name: &str) -> Vec<String> {
    match name {
        "prompt-answered" => vec![
            "ask".to_owned(),
            "call pipeline_fixtures:needs_name".to_owned(),
        ],
        "di-cache-chain-lifo" => vec![
            "provide plan pipeline_fixtures:get_shared".to_owned(),
            "provide run pipeline_fixtures:get_shared".to_owned(),
            "provide plan pipeline_fixtures:get_chained".to_owned(),
            "provide run pipeline_fixtures:get_chained".to_owned(),
            "provide plan pipeline_fixtures:get_one".to_owned(),
            "provide run pipeline_fixtures:get_one".to_owned(),
            "provide plan pipeline_fixtures:get_two".to_owned(),
            "provide run pipeline_fixtures:get_two".to_owned(),
            "call pipeline_fixtures:di_handler".to_owned(),
        ],
        other => panic!("no crossing expectation for {other}"),
    }
}

fn assert_crossings(name: &str, argv: Option<Vec<String>>, want: Vec<String>) {
    let (document, bound_argv) = fixture_case(name);
    let argv = argv.unwrap_or(bound_argv);
    Python::attach(|py| {
        let probe = Py::new(py, Probe::default()).expect("the probe");
        let host = Py::new(py, PyHost::new(probe.clone_ref(py).into_any())).expect("the host");
        let handle = PyHandle::new(
            host,
            Capabilities {
                width: 80,
                color: false,
                tty: false,
                unicode: true,
                interactive: true,
                cancelled: false,
            },
        );
        // The GIL is released for the run: the crossings take it
        // back themselves, or the Python side fails the assertion.
        let outcome = py.detach(|| {
            run_document(&document, &argv, &HashMap::new(), Some("1.2.3"), &handle).unwrap_or_else(
                |failure| panic!("{name}: the run failed: {}", failure.text_error()),
            )
        });
        let crossings = probe
            .borrow(py)
            .crossings
            .lock()
            .expect("the probe is not poisoned")
            .clone();
        // Diagnostic: a passing case stays silent and the failing one
        // prints its whole state before the assert's panic, where the
        // annotation window can still see it.
        if outcome.exit_code != 0 || outcome.records != "[\"ok\"]" || crossings != want {
            eprintln!(
                "=== {name}: exit={} records={:?} stderr={:?} trace={crossings:?} want={want:?}",
                outcome.exit_code, outcome.records, outcome.stderr
            );
        }
        assert_eq!(
            outcome.exit_code, 0,
            "{name}: exit code\n{}",
            outcome.stderr
        );
        assert_eq!(outcome.records, "[\"ok\"]", "{name}: records");
        assert_eq!(crossings, want, "{name}: crossings, in order");
    });
}

#[test]
fn every_crossing_holds_the_gil_for_the_python_call() {
    for name in ["prompt-answered", "di-cache-chain-lifo"] {
        let want = crossings_of(name);
        assert_crossings(name, None, want);
    }
}

#[test]
fn hosts_without_new_hooks_keep_builtin_conversion() {
    let argv = vec!["go".to_owned(), "--name".to_owned(), "acme".to_owned()];
    let want = vec!["call pipeline_fixtures:needs_name".to_owned()];
    assert_crossings("prompt-answered", Some(argv), want);
}
