//! `agents mcp`: the exposed commands as MCP tools, over stdio (task-96).
//!
//! The reference hands the protocol to the Python SDK's low-level server and
//! answers two methods. This face speaks the protocol itself: one JSON-RPC
//! object per line on the client's streams, the same methods answered and the
//! same shapes returned. The choice between `rmcp` and this framing is recorded
//! in the task file: the workspace declares `rmcp`, but the two facts this
//! server has to get exactly right -- the order of the answers and the drain --
//! are the ones a loop of one line in, one answer out makes plain, and the
//! lock this build is made against carries `rmcp` without an edge from here.
//!
//! What a tool call is: one run of the pipeline over the command the tool
//! names. The declaration comes from the document, the bodies from the host
//! that called us, and the answer is the record the command produced -- the
//! same engine, the same renderers and the same refusals as the command line.
//!
//! The drain, and why this face does not need one: the reference's SDK stops
//! the moment its input ends, so a client that pipelines its requests and
//! closes at once would lose the answers to what the server had already read.
//! This loop reads one line, answers it, and only then reads the next, so at
//! the end of input there is never a request in hand and never an answer owed.

use std::path::PathBuf;
use std::sync::Mutex;

use narthex_core::agents::{Policy, exposure, tool};
use narthex_core::argv::{Bound, Options, Origin, Source};
use narthex_core::failures::Failure;
use narthex_core::host::{
    BoxFuture, Capabilities, Cx, Function, Host, Provision, Provisioned, Question, Sink,
};
use narthex_core::ir::model::{Document, Input};
use narthex_core::pipeline::{self, Executor, ThreadExecutor};
use narthex_core::render::Layout;
use narthex_core::serde_json::{self, Map, Value, json};

/// The protocol version this server answers with when the client names none.
const PROTOCOL: &str = "2025-06-18";

/// The argument every tool carries besides its inputs: whether to run the plan
/// steps without their bodies.
const DRY_RUN: &str = "dry_run";

/// A sink that keeps nothing: the records of a tool call are the tool's answer,
/// so nothing a run writes to its stdout reaches the client's stream.
#[derive(Default)]
struct Discard {
    held: Mutex<()>,
}

impl Sink for Discard {
    fn write(&self, _bytes: &[u8]) {
        // The lock is what makes the sink `Sync`; nothing is kept.
        drop(self.held.lock());
    }

    fn flush(&self) {}
}

/// The host of one tool call: the server's log for everything a run writes,
/// no terminal, and the bodies of the host that called us.
///
/// A tool call is not a person at a terminal: there is nobody to prompt, the
/// width is 80 columns and styles are off -- what the reference's `McpHost`
/// answers too.
struct CallHost<'a> {
    outer: &'a dyn Host,
    out: Discard,
}

impl Host for CallHost<'_> {
    fn stdout(&self) -> &dyn Sink {
        &self.out
    }

    fn stderr(&self) -> &dyn Sink {
        self.outer.stderr()
    }

    fn capabilities(&self) -> Capabilities {
        Capabilities {
            width: 80,
            color: false,
            tty: false,
            unicode: true,
            interactive: false,
            cancelled: false,
        }
    }

    fn environment(&self) -> std::collections::HashMap<String, String> {
        self.outer.environment()
    }

    fn working_directory(&self) -> Option<PathBuf> {
        self.outer.working_directory()
    }

    fn overrides(&self) -> Map<String, Value> {
        self.outer.overrides()
    }

    fn configure(&self, _no_input: bool, _no_color: bool) {
        // A tool call is never prompted and never styled.
    }

    fn finish(&self) {
        self.outer.stderr().flush();
    }

    fn settings_in_host(&self) -> bool {
        self.outer.settings_in_host()
    }

    fn default_factory(&self, path: &[String], param: &Input) -> Result<Option<Function>, Failure> {
        self.outer.default_factory(path, param)
    }

    fn convert(
        &self,
        path: &[String],
        param: &Input,
        raw: &str,
        what: &str,
        item: bool,
    ) -> Result<Value, Failure> {
        self.outer.convert(path, param, raw, what, item)
    }

    fn view(&self, value: &Value, cx: &Cx<'_>) -> BoxFuture<'_, Result<Option<String>, Failure>> {
        self.outer.view(value, cx)
    }

    fn help(
        &self,
        path: &[String],
        asked: bool,
        cx: &Cx<'_>,
    ) -> BoxFuture<'_, Result<Option<String>, Failure>> {
        self.outer.help(path, asked, cx)
    }

    fn call(
        &self,
        function: &Function,
        args: Map<String, Value>,
        cx: &Cx<'_>,
    ) -> BoxFuture<'_, Result<Value, Failure>> {
        self.outer.call(function, args, cx)
    }

    fn provide(
        &self,
        function: &Function,
        phase: Provision<'_>,
        cx: &Cx<'_>,
    ) -> BoxFuture<'_, Result<Provisioned, Failure>> {
        self.outer.provide(function, phase, cx)
    }

    fn ask(&self, question: Question, cx: &Cx<'_>) -> BoxFuture<'_, Result<Value, Failure>> {
        self.outer.ask(question, cx)
    }
}

/// The server of one app: its document, the surface it declared, and the
/// streams the calling host offers.
pub struct Server<'a> {
    document: &'a Document,
    policy: &'a Policy,
    name: String,
    help: String,
    version: Option<String>,
}

impl<'a> Server<'a> {
    /// A server over `document`, exposing what `policy` exposes, called `name`
    /// and described by `help` -- the three facts the handshake answers with.
    pub fn new(document: &'a Document, policy: &'a Policy, version: Option<String>) -> Server<'a> {
        Server {
            document,
            policy,
            name: policy.name_of(&document.node.name).to_string(),
            help: document
                .node
                .full
                .as_ref()
                .map(|full| full.help.clone())
                .unwrap_or_default(),
            version,
        }
    }

    /// Serve until the client's input ends.
    ///
    /// One line is read, answered, and only then is the next line read, so an
    /// answer is never owed when the input ends -- what the reference's drain
    /// exists to make true for the Python SDK.
    pub fn serve(&self, host: &dyn Host) -> Result<(), Failure> {
        let Some(input) = host.stdin() else {
            return Err(Failure::internal(
                "agents mcp: this host has no input to read the protocol from",
            ));
        };
        let out = host.stdout();
        while let Some(line) = input.read_line("") {
            if line.trim().is_empty() {
                continue;
            }
            let message = match serde_json::from_str::<Value>(&line) {
                Ok(message) => message,
                Err(error) => {
                    Self::reply_to(
                        out,
                        &json!({
                            "jsonrpc": "2.0",
                            "id": Value::Null,
                            "error": {"code": -32700, "message": format!("parse error: {error}")},
                        }),
                    );
                    continue;
                }
            };
            self.dispatch(host, out, &message);
        }
        Ok(())
    }

    /// What one message asks for, and the answer to it.
    fn dispatch(&self, host: &dyn Host, out: &dyn Sink, message: &Value) {
        let method = message["method"].as_str().unwrap_or_default();
        let params = message.get("params").cloned().unwrap_or(Value::Null);
        // A notification is a message the client does not want an answer to.
        let Some(id) = message.get("id").cloned() else {
            return;
        };
        match method {
            "initialize" => Self::reply_to(
                out,
                &json!({
                    "jsonrpc": "2.0",
                    "id": id,
                    "result": {
                        "capabilities": {"tools": {"listChanged": false}},
                        "instructions": self.help,
                        "protocolVersion": params["protocolVersion"].as_str().unwrap_or(PROTOCOL),
                        "serverInfo": {"name": self.name, "version": self.version()},
                    },
                }),
            ),
            "ping" => Self::reply_to(out, &json!({"jsonrpc": "2.0", "id": id, "result": {}})),
            "tools/list" => Self::reply_to(
                out,
                &json!({"jsonrpc": "2.0", "id": id, "result": {"tools": self.tools()}}),
            ),
            "tools/call" => Self::reply_to(out, &self.call(host, &id, &params)),
            other => Self::reply_to(
                out,
                &json!({
                    "jsonrpc": "2.0",
                    "id": id,
                    "error": {"code": -32601, "message": format!("unknown method {other}")},
                }),
            ),
        }
    }

    /// What `tools/list` answers: one tool for each exposed command, in the
    /// order the tree declares them.
    fn tools(&self) -> Vec<Value> {
        self.exposed().iter().map(tool::tool_definition).collect()
    }

    /// The commands this server offers, in declaration order.
    fn exposed(&self) -> Vec<exposure::Target<'_>> {
        exposure::exposed_targets(&self.document.node, self.policy)
    }

    /// What `tools/call` answers: one run of the command the tool names.
    fn call(&self, host: &dyn Host, id: &Value, params: &Value) -> Value {
        let name = params["name"].as_str().unwrap_or_default();
        let arguments = match params.get("arguments").cloned().unwrap_or(Value::Null) {
            Value::Object(fields) => fields,
            Value::Null => Map::new(),
            other => {
                return failure_reply(
                    id,
                    &Failure::usage(format!(
                        "arguments must be an object, not {}",
                        kind_of(&other)
                    )),
                );
            }
        };
        let targets = self.exposed();
        let Some(target) = targets.iter().find(|target| target.tool_name() == name) else {
            return json!({
                "jsonrpc": "2.0",
                "id": id,
                "error": {"code": -32602, "message": format!("unknown tool '{name}'")},
            });
        };
        let declared: Vec<String> = target
            .mount
            .command
            .params
            .iter()
            .map(|param| param.name.clone())
            .collect();
        let mut known = declared.clone();
        known.push(DRY_RUN.to_string());
        let unknown = arguments.keys().find(|name| !known.contains(name)).cloned();
        if let Some(first) = unknown {
            let mut sorted = known.clone();
            sorted.sort();
            let refused = Failure::usage(format!("unknown argument '{first}' for {name}"))
                .with_hint(format!("known arguments: {}", sorted.join(", ")));
            return failure_reply(id, &refused);
        }
        let dry_run = match arguments.get(DRY_RUN) {
            None => false,
            Some(Value::Bool(flag)) => *flag,
            Some(other) => {
                return failure_reply(
                    id,
                    &Failure::usage(format!("dry_run must be a boolean, not {}", kind_of(other))),
                );
            }
        };
        let mut values = arguments;
        values.remove(DRY_RUN);
        let bound = Bound {
            // The path a line is bound to carries the app's own name first,
            // which is what the pipeline walks from.
            path: target.path.iter().map(|word| (*word).to_string()).collect(),
            values,
            origins: declared
                .iter()
                .map(|name| Origin {
                    name: name.clone(),
                    source: Source::Argv,
                })
                .collect(),
            options: Options {
                json: true,
                dry_run,
                no_input: true,
                no_color: true,
                ..Options::default()
            },
        };
        let inner = CallHost {
            outer: host,
            out: Discard::default(),
        };
        let report = ThreadExecutor.block_on(pipeline::run_bound(
            self.document,
            bound,
            &host.environment(),
            Layout::Plain,
            &inner,
        ));
        match report.failure {
            Some(failure) => failure_reply(id, &failure),
            None => success_reply(id, &report.records),
        }
    }

    /// The version the handshake carries: the app's own, else `0.0.0`.
    fn version(&self) -> String {
        self.version.clone().unwrap_or_else(|| "0.0.0".to_string())
    }

    /// Write one message and flush it: the client reads the answer as it is
    /// made, not when the server is done.
    fn reply_to(out: &dyn Sink, message: &Value) {
        let text = serde_json::to_string(message).unwrap_or_else(|_| "{}".to_string());
        out.write(text.as_bytes());
        out.write(b"\n");
        out.flush();
    }
}

/// What a failed tool call answers: the message a person would read, and the
/// failure body a client can act on.
fn failure_reply(id: &Value, failure: &Failure) -> Value {
    let message = failure.message.clone();
    // The reference's own order, key for key.
    let mut body = json!({
        "kind": failure.kind,
        "code": failure.code,
        "message": message,
        "exit_code": failure.exit_code,
    });
    if let Some(hint) = &failure.hint {
        body["hint"] = json!(hint);
    }
    json!({
        "jsonrpc": "2.0",
        "id": id,
        "result": {
            "content": [{"text": message, "type": "text"}],
            "isError": true,
            "structuredContent": {"error": body},
        },
    })
}

/// What a tool call that answered answers: one text block per record, and the
/// same records as a structured value.
fn success_reply(id: &Value, records: &[Value]) -> Value {
    let content: Vec<Value> = records
        .iter()
        .map(|record| json!({"text": line(record), "type": "text"}))
        .collect();
    let value = match records {
        [] => Value::Null,
        [one] => one.clone(),
        many => Value::Array(many.to_vec()),
    };
    json!({
        "jsonrpc": "2.0",
        "id": id,
        "result": {
            "content": content,
            "isError": false,
            "structuredContent": {"result": value},
        },
    })
}

/// One record as a tool result carries it: one JSON value, one line.
fn line(record: &Value) -> String {
    serde_json::to_string(record).unwrap_or_else(|_| "null".to_string())
}

/// The type name a JSON value has, for the refusal that needs it.
fn kind_of(value: &Value) -> &'static str {
    match value {
        Value::Null => "null",
        Value::Bool(_) => "bool",
        Value::Number(number) if number.is_f64() => "float",
        Value::Number(_) => "int",
        Value::String(_) => "str",
        Value::Array(_) => "list",
        Value::Object(_) => "dict",
    }
}
