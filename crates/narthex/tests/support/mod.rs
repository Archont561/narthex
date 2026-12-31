//! The reference app, defined with the builder (task-35 AC#3): the apps
//! `pipeline_fixtures.py` declares, assembled here from the same
//! declarations — commands, providers and middleware — so the suite can
//! run them through the facade's own `run_with` and judge them by the
//! answers Python's engine produced.
//!
//! Every body logs to the run's trace the way the reference's functions
//! append to theirs, which is what makes the order — hooks root inwards,
//! providers depth-first through the graph, generators unwound last in
//! first out, prompts between them — comparable as bytes.

use std::sync::{Arc, Mutex};

use narthex::failures::Failure;
use narthex::host::Provided;
use narthex::serde_json::{Map, Value, json};
use narthex::{App, Body, Command, Depend, Param, Provider};

/// What the bodies log, in order: the trace the fixtures compare.
pub type Trace = Arc<Mutex<Vec<String>>>;

/// One empty trace, shared by the app's bodies and the test's answers.
pub fn trace() -> Trace {
    Arc::new(Mutex::new(Vec::new()))
}

fn log_line(trace: &Trace, line: &str) {
    trace
        .lock()
        .expect("the trace is not poisoned")
        .push(line.to_string());
}

/// A body that writes one line to the trace and answers with nothing —
/// what a hook that only observes appends.
pub fn logged(trace: &Trace, line: &str) -> Body {
    let trace = trace.clone();
    let line = line.to_string();
    Box::new(move |_, _| {
        let trace = trace.clone();
        let line = line.clone();
        Box::pin(async move {
            log_line(&trace, &line);
            Ok(Value::Null)
        })
    })
}

/// A body that writes one line to the trace and answers with a record.
pub fn logged_record(trace: &Trace, line: &str, record: Value) -> Body {
    let trace = trace.clone();
    let line = line.to_string();
    Box::new(move |_, _| {
        let trace = trace.clone();
        let line = line.clone();
        let record = record.clone();
        Box::pin(async move {
            log_line(&trace, &line);
            Ok(record)
        })
    })
}

/// A body that fails with one failure — the reference's raises.
fn failing(failure: Failure) -> Body {
    Box::new(move |_, _| {
        let failure = failure.clone();
        Box::pin(async move { Err(failure) })
    })
}

/// A body that answers with the argument it was handed under `key` —
/// what a handler that returns its parameter does.
fn returns_argument(key: &str) -> Body {
    let key = key.to_string();
    Box::new(move |_plan, args| {
        let key = key.clone();
        Box::pin(async move { Ok(args.get(&key).cloned().unwrap_or(Value::Null)) })
    })
}

/// The Python repr the reference's after hooks write: a string in
/// quotes, a list of them the way Python prints a list.
fn py_repr(value: &Value) -> String {
    match value {
        Value::Array(items) => format!(
            "[{}]",
            items.iter().map(py_repr).collect::<Vec<_>>().join(", ")
        ),
        Value::String(text) => format!("'{text}'"),
        other => other.to_string(),
    }
}

/// The exit code an after hook's outcome carries, as the reference's
/// hooks format it.
fn outcome_code(args: &Map<String, Value>) -> String {
    args.get("outcome")
        .and_then(|outcome| outcome.get("exit_code"))
        .map(|code| code.to_string())
        .unwrap_or_default()
}

/// The records an after hook's outcome carries, in Python's spelling.
fn outcome_records(args: &Map<String, Value>) -> String {
    args.get("outcome")
        .and_then(|outcome| outcome.get("records"))
        .map(py_repr)
        .unwrap_or_default()
}

/// The app one case runs, or an error when the suite names no declaration.
/// Cases that share a declaration share the function, exactly as the fixtures
/// share `help_app`.
pub fn try_app_for(case: &str, trace: &Trace) -> Result<App, String> {
    let app = match case {
        "hooks-order" => hooks_order(trace),
        "before-refuses" => before_refuses(trace),
        "after-sees-outcome" => after_sees_outcome(trace),
        "after-hook-fails" => after_hook_fails(),
        "first-failure-wins" => first_failure_wins(),
        "di-cache-chain-lifo" => di_cache_chain_lifo(trace),
        "di-fresh" => di_fresh(trace),
        "di-failure-thrown-in" => di_failure_thrown_in(trace),
        "di-unwind-replaces" => di_unwind_replaces(trace),
        "prompt-answered" | "prompt-refused" => prompt_app(),
        "env-beats-default" => env_app(),
        "help-asked"
        | "help-group-without-command"
        | "help-json-asked"
        | "help-json-group"
        | "version-unknown" => help_app(""),
        "version-answered" => help_app("1.2.3"),
        "json-records" => record_app(),
        "pipe-records" => rows_app(),
        "dry-run" => dry_run_app(),
        "unknown-option" => silent_app(),
        other => return Err(format!("no reference app declares {other}")),
    };
    Ok(app)
}

/// The app one case runs, preserving the test suite's panic-on-unknown-name
/// behavior for callers that already require a declared fixture.
pub fn app_for(case: &str, trace: &Trace) -> App {
    try_app_for(case, trace).unwrap_or_else(|error| panic!("{error}"))
}

/// `demo show` and `demo tools go`, with `shell` behind them — the app
/// the help, version and record fixtures run (`help_app`).
fn help_app(version: &str) -> App {
    App::builder("demo")
        .version(version)
        .command(
            Command::new("show")
                .summary("Show one thing.")
                .returns("str", &[])
                .handler("pipeline_fixtures", "show_handler", |_| async {
                    Ok(json!("shown"))
                }),
        )
        .include(
            App::builder("tools").command(
                Command::new("go")
                    .summary("Go one place.")
                    .returns("str", &[])
                    .handler("pipeline_fixtures", "go_handler", |_| async {
                        Ok(json!("went"))
                    }),
            ),
        )
        .build()
}

/// The hooks fixture: root and sub declare their own, and the document
/// composes the chain both sides see.
fn hooks_order(trace: &Trace) -> App {
    App::builder("demo")
        .before_plan(
            "pipeline_fixtures",
            "hooks_root_before",
            logged(trace, "before root"),
        )
        .after_plan(
            "pipeline_fixtures",
            "hooks_root_after",
            logged(trace, "after root"),
        )
        .include(
            App::builder("sub")
                .before_plan(
                    "pipeline_fixtures",
                    "hooks_sub_before",
                    logged(trace, "before sub"),
                )
                .after_plan(
                    "pipeline_fixtures",
                    "hooks_sub_after",
                    logged(trace, "after sub"),
                )
                .command(Command::new("go").returns("str", &[]).handler_plan(
                    "pipeline_fixtures",
                    "hooks_handler",
                    logged_record(trace, "handler", json!("ok")),
                )),
        )
        .build()
}

/// A refusal before anything is asked: the command never runs, and the
/// after hook still sees the outcome.
fn before_refuses(trace: &Trace) -> App {
    App::builder("demo")
        .before("pipeline_fixtures", "refusing_before", |_| async {
            Err(Failure::refused("not today").with_hint("try tomorrow"))
        })
        .after("pipeline_fixtures", "refusing_after", {
            let trace = trace.clone();
            move |args: Map<String, Value>| {
                let trace = trace.clone();
                async move {
                    let line = format!("after {}", outcome_code(&args));
                    log_line(&trace, &line);
                    Ok(Value::Null)
                }
            }
        })
        .command(
            Command::new("go")
                .returns("str", &[])
                .param(Param::field("name").prompt("Name"))
                .handler_plan("pipeline_fixtures", "needs_name", returns_argument("name")),
        )
        .build()
}

/// An after hook that writes what the command ended with.
fn after_sees_outcome(trace: &Trace) -> App {
    App::builder("demo")
        .after("pipeline_fixtures", "sees_after", {
            let trace = trace.clone();
            move |args: Map<String, Value>| {
                let trace = trace.clone();
                async move {
                    let line = format!("after {} {}", outcome_code(&args), outcome_records(&args));
                    log_line(&trace, &line);
                    Ok(Value::Null)
                }
            }
        })
        .command(Command::new("go").returns("str", &[]).handler(
            "pipeline_fixtures",
            "sees_handler",
            |_| async { Ok(json!("fine")) },
        ))
        .build()
}

/// A failing after hook: the run already succeeded, the refusal is the
/// run's now — and the records it wrote stay written.
fn after_hook_fails() -> App {
    App::builder("demo")
        .after("pipeline_fixtures", "failing_after", |_| async {
            Err(Failure::refused("the output is not acceptable"))
        })
        .command(Command::new("go").returns("str", &[]).handler(
            "pipeline_fixtures",
            "ok_handler",
            |_| async { Ok(json!("ok")) },
        ))
        .build()
}

/// A command that fails and an after hook that fails: the first
/// failure wins.
fn first_failure_wins() -> App {
    App::builder("demo")
        .after("pipeline_fixtures", "winning_after", |_| async {
            Err(Failure::refused("hook failed"))
        })
        .command(Command::new("go").handler_plan(
            "pipeline_fixtures",
            "failing_handler",
            failing(Failure::internal("command failed")),
        ))
        .build()
}

/// The DI fixture: five slots, one shared value cached once, a chain
/// built through the graph, two generators unwound last in first out.
fn di_cache_chain_lifo(trace: &Trace) -> App {
    App::builder("demo")
        .command(
            Command::new("go")
                .returns("str", &[])
                .handler_plan("pipeline_fixtures", "di_handler", di_handler(trace))
                .depend(
                    Depend::new("get_shared", "pipeline_fixtures", "get_shared")
                        .returns("str", &[]),
                )
                .depend(
                    Depend::new("get_shared", "pipeline_fixtures", "get_shared")
                        .returns("str", &[]),
                )
                .depend(
                    Depend::new("get_chained", "pipeline_fixtures", "get_chained")
                        .returns("str", &[]),
                )
                .depend(Depend::new("get_one", "pipeline_fixtures", "get_one").returns("str", &[]))
                .depend(Depend::new("get_two", "pipeline_fixtures", "get_two").returns("str", &[])),
        )
        .provider(
            "pipeline_fixtures",
            "get_shared",
            Provider::new({
                let trace = trace.clone();
                move |_| {
                    let trace = trace.clone();
                    async move {
                        log_line(&trace, "provide shared");
                        Ok(Provided {
                            value: json!("shared"),
                            disposer: None,
                        })
                    }
                }
            }),
        )
        .provider(
            "pipeline_fixtures",
            "get_chained",
            Provider::new({
                let trace = trace.clone();
                move |args: Map<String, Value>| {
                    let trace = trace.clone();
                    async move {
                        log_line(&trace, "enter chained");
                        let shared = args
                            .get("shared")
                            .and_then(Value::as_str)
                            .unwrap_or_default();
                        Ok(Provided {
                            value: json!(format!("chained:{shared}")),
                            disposer: None,
                        })
                    }
                }
            })
            .need("shared", "pipeline_fixtures", "get_shared"),
        )
        .provider(
            "pipeline_fixtures",
            "get_one",
            generator(trace, "enter one", "exit one", "one"),
        )
        .provider(
            "pipeline_fixtures",
            "get_two",
            generator(trace, "enter two", "exit two", "two"),
        )
        .build()
}

/// The `use_cache=False` fixture: the same provider built twice.
fn di_fresh(trace: &Trace) -> App {
    App::builder("demo")
        .command(
            Command::new("go")
                .returns("str", &[])
                .handler(
                    "pipeline_fixtures",
                    "fresh_handler",
                    |args: Map<String, Value>| async move {
                        let fresh = args
                            .get("pipeline_fixtures:get_fresh")
                            .and_then(Value::as_str)
                            .unwrap_or_default();
                        Ok(json!(format!("{fresh}{fresh}")))
                    },
                )
                .depend(
                    Depend::new("get_fresh", "pipeline_fixtures", "get_fresh")
                        .returns("str", &[])
                        .fresh(),
                )
                .depend(
                    Depend::new("get_fresh", "pipeline_fixtures", "get_fresh")
                        .returns("str", &[])
                        .fresh(),
                ),
        )
        .provider(
            "pipeline_fixtures",
            "get_fresh",
            Provider::new({
                let trace = trace.clone();
                move |_| {
                    let trace = trace.clone();
                    async move {
                        log_line(&trace, "provide fresh");
                        Ok(Provided {
                            value: json!("fresh"),
                            disposer: None,
                        })
                    }
                }
            }),
        )
        .build()
}

/// The fixture where the command's failure is thrown into the
/// generator at its yield: it swallows the failure, and the run ends
/// with the error it already had.
fn di_failure_thrown_in(trace: &Trace) -> App {
    App::builder("demo")
        .command(
            Command::new("go")
                .handler_plan(
                    "pipeline_fixtures",
                    "throwing_handler",
                    failing(Failure::internal("command failed")),
                )
                .depend(Depend::new("watched", "pipeline_fixtures", "watched").returns("str", &[])),
        )
        .provider(
            "pipeline_fixtures",
            "watched",
            Provider::new({
                let enter = trace.clone();
                let seen = trace.clone();
                move |_| {
                    let enter = enter.clone();
                    let seen = seen.clone();
                    async move {
                        log_line(&enter, "enter watched");
                        Ok(Provided {
                            value: json!("v"),
                            disposer: Some(Box::new(move |error| {
                                let seen = seen.clone();
                                Box::pin(async move {
                                    if error.is_some() {
                                        // Every failure the framework
                                        // raises is a NarthexError, and
                                        // the reference catches those.
                                        log_line(&seen, "saw command failed");
                                    }
                                    Ok(())
                                })
                            })),
                        })
                    }
                }
            }),
        )
        .build()
}

/// The fixture where unwinding raises: the refusal replaces the run's
/// own failure, the way Python's `Resolver.aclose` lets it.
fn di_unwind_replaces(trace: &Trace) -> App {
    App::builder("demo")
        .command(
            Command::new("go")
                .handler_plan(
                    "pipeline_fixtures",
                    "replacing_handler",
                    failing(Failure::internal("command failed")),
                )
                .depend(
                    Depend::new("replacing", "pipeline_fixtures", "replacing").returns("str", &[]),
                ),
        )
        .provider(
            "pipeline_fixtures",
            "replacing",
            Provider::new({
                let enter = trace.clone();
                let cleanup = trace.clone();
                move |_| {
                    let enter = enter.clone();
                    let cleanup = cleanup.clone();
                    async move {
                        log_line(&enter, "enter replacing");
                        Ok(Provided {
                            value: json!("v"),
                            disposer: Some(Box::new(move |error| {
                                let cleanup = cleanup.clone();
                                Box::pin(async move {
                                    if error.is_some() {
                                        log_line(&cleanup, "cleanup");
                                        return Err(Failure::refused("cleanup refused"));
                                    }
                                    Ok(())
                                })
                            })),
                        })
                    }
                }
            }),
        )
        .build()
}

/// The prompt fixture: a required field the line does not supply.
fn prompt_app() -> App {
    App::builder("demo")
        .command(
            Command::new("go")
                .returns("str", &[])
                .param(Param::field("name").prompt("Name"))
                .handler_plan("pipeline_fixtures", "needs_name", returns_argument("name")),
        )
        .build()
}

/// The environment fixture: an option whose default the environment
/// beats.
fn env_app() -> App {
    App::builder("demo")
        .command(
            Command::new("go")
                .returns("str", &[])
                .param(Param::option("mode").env("DEMO_MODE").default("fast"))
                .handler_plan("pipeline_fixtures", "env_handler", returns_argument("mode")),
        )
        .build()
}

/// The record fixtures: a map as one record, a list of rows the pipe
/// lays out as TSV.
fn record_app() -> App {
    App::builder("demo")
        .command(Command::new("go").returns("dict[str, Any]", &[]).handler(
            "pipeline_fixtures",
            "record_handler",
            |_| async { Ok(json!({"name": "invoice", "total": 12})) },
        ))
        .build()
}

fn rows_app() -> App {
    App::builder("demo")
        .command(
            Command::new("go")
                .returns("list[dict[str, Any]]", &[])
                .handler("pipeline_fixtures", "rows_handler", |_| async {
                    Ok(json!([
                        {"name": "a", "n": 1},
                        {"name": "b", "n": 2}
                    ]))
                }),
        )
        .build()
}

/// The dry-run fixture: the body declares its writes through the shared plan.
fn dry_run_app() -> App {
    App::builder("demo")
        .command(Command::new("go").handler_plan(
            "pipeline_fixtures",
            "dry_run_handler",
            |plan, _| async move {
                plan.record("add an invoice");
                plan.record("send it");
                Ok(Value::Null)
            },
        ))
        .build()
}

/// The unknown-option fixture: a command that never gets to run.
fn silent_app() -> App {
    App::builder("demo")
        .command(Command::new("go").returns("str", &[]).handler(
            "pipeline_fixtures",
            "silent_handler",
            |_| async { Ok(json!("never")) },
        ))
        .build()
}

/// The DI handler: the values arrive under the providers' own keys,
/// which is what the fixture's result spells out.
fn di_handler(trace: &Trace) -> Body {
    let trace = trace.clone();
    Box::new(move |_plan, args| {
        let trace = trace.clone();
        Box::pin(async move {
            log_line(&trace, "handler");
            let slot = |key: &str| {
                args.get(key)
                    .and_then(Value::as_str)
                    .unwrap_or_default()
                    .to_string()
            };
            Ok(json!(format!(
                "{}{}{}{}{}",
                slot("pipeline_fixtures:get_shared"),
                slot("pipeline_fixtures:get_shared"),
                slot("pipeline_fixtures:get_chained"),
                slot("pipeline_fixtures:get_one"),
                slot("pipeline_fixtures:get_two"),
            )))
        })
    })
}

/// A generator provider: it logs at its yield, and its disposer logs
/// the line the reference's generator reaches when the run resumes it —
/// or lets the run's failure travel on when one is thrown in.
fn generator(trace: &Trace, enter: &str, exit: &str, value: &str) -> Provider {
    let on_enter = trace.clone();
    let on_exit = trace.clone();
    let enter = enter.to_string();
    let exit = exit.to_string();
    let value = value.to_string();
    Provider::new(move |_| {
        let on_enter = on_enter.clone();
        let on_exit = on_exit.clone();
        let enter = enter.clone();
        let exit = exit.clone();
        let value = value.clone();
        async move {
            log_line(&on_enter, &enter);
            Ok(Provided {
                value: json!(value),
                disposer: Some(Box::new(move |error| {
                    let on_exit = on_exit.clone();
                    let exit = exit.clone();
                    Box::pin(async move {
                        match error {
                            None => {
                                log_line(&on_exit, &exit);
                                Ok(())
                            }
                            // A generator with no handler lets the
                            // thrown failure out; the run ends with it.
                            Some(failure) => Err(failure),
                        }
                    })
                })),
            })
        }
    })
}
