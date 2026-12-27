//! The invoices app in Rust: `examples/invoice-py` written the other way.
//!
//! The Python twin is the reference -- nine commands, a renderer, a template,
//! hooks, a secret, a plan. This is the same app assembled with the builder
//! (`App::builder`, `Command`, `Param`, `Depend`, `Provider`), so the two
//! files can be read side by side, and the differential harness
//! (`conformance/invoices`, `crossgrain run invoices-parity`) runs both over
//! one script.
//!
//! The app declares its own renderers (task-72), so `new`, `list`, `show`,
//! `send`, `pay` and `summary` read here exactly as they do there: the
//! pipeline asks the host for the renderer of the declared type before it
//! draws anything itself, and `list`/`summary` render per item because the
//! command returns `list[Invoice]` and `list[SummaryRow]`.
//!
//! The app declares its writes (task-72's third criterion): `new`, `send` and
//! `pay` take the plan (`handler_plan`), so a `--dry-run` records the step
//! and writes nothing, and the before hook reads `plan.dry_run()` — Python's
//! `ctx.dry` — to say so. `--dry-run` runs in the harness beside every other
//! command now.

#![allow(clippy::result_large_err)]

pub mod store;

use std::path::PathBuf;

use narthex::failures::Failure;
use narthex::host::{Plan, Provided};
use narthex::render::Layout;
use narthex::serde_json::{Map, Value, json};
use narthex::{App, Application, Command, Depend, Param, Provider};

use crate::store::Invoice;

/// The module every body is filed under: the IR's name for this app's code,
/// and the first half of the key a dependency's value crosses under.
pub const MODULE: &str = "invoice";

/// The store dependency: the provider's name, and the handler's parameter.
const GET_STORE: &str = "get_store";

/// The app `main` runs.
pub struct Invoices;

impl Application for Invoices {
    fn app() -> App {
        app()
    }
}

/// The app: eight commands, one provider, one after hook — the Python twin's
/// declarations, in the same order.
/// How one invoice reads to a person: the text view the Python app declares
/// for its own shape, character for character.
fn invoice_text(invoice: &Value) -> String {
    let id = invoice
        .get("id")
        .and_then(Value::as_i64)
        .unwrap_or_default();
    let customer = invoice.get("customer").and_then(Value::as_str);
    let customer = customer.unwrap_or_default();
    let amount = invoice.get("amount").and_then(Value::as_f64);
    let amount = amount.unwrap_or_default();
    let state = invoice.get("state").and_then(Value::as_str);
    let state = state.unwrap_or_default();
    let due = if state == "paid" {
        ""
    } else {
        " — outstanding"
    };
    format!("#{id:<4} {customer:<20} {amount:>10.2}  {state}{due}")
}

/// One summary row, laid out the way the Python app's `summary.txt.j2` lays it
/// out: the template stays Python, the registration is what both engines carry.
fn summary_text(row: &Value) -> String {
    let customer = row.get("customer").and_then(Value::as_str);
    let customer = customer.unwrap_or_default();
    let count = row.get("count").and_then(Value::as_i64).unwrap_or_default();
    let amount = row.get("amount").and_then(Value::as_f64);
    let amount = amount.unwrap_or_default();
    let plural = if count == 1 { "" } else { "s" };
    format!("{customer:<20} {amount:>8.2}  ({count} invoice{plural})")
}

/// What a writing body returns: the invoice it wrote as a record, or `null`
/// in a dry run, where the step was recorded and nothing was written.
fn record(written: Option<Invoice>) -> Value {
    written.map_or(Value::Null, |invoice| invoice.record())
}

/// What a body's `value` argument is, or the null a missing one answers with.
pub fn app() -> App {
    App::builder("invoice")
        .help("Keep a small ledger of invoices.")
        // The drawing the Python twin gets by having Rich installed: the box
        // table and the tree (task-74). In Rust the choice is spelled.
        .output(Layout::Rich)
        // The Python twin's `announce`: what every command of this app says
        // before it runs, in a dry run only. `plan.dry_run()` is its
        // `ctx.dry`.
        .before_plan(
            MODULE,
            "announce",
            |plan: Plan, _args: Map<String, Value>| async move {
                if plan.dry_run() {
                    eprintln!("(dry run: nothing will be written)");
                }
                Ok(Value::Null)
            },
        )
        .after(MODULE, "summarise", |args: Map<String, Value>| async move {
            // The Python twin's after hook: a command that wrote nothing says
            // so, so that a silent success is never a mystery.
            let outcome = args.get("outcome").cloned();
            let outcome = outcome.unwrap_or(Value::Null);
            let code = outcome.get("exit_code").and_then(Value::as_i64);
            let failed = code.unwrap_or(0) != 0;
            let empty = outcome
                .get("records")
                .and_then(Value::as_array)
                .map(|records| records.is_empty())
                .unwrap_or(true);
            if !failed && empty {
                eprintln!("(nothing to do)");
            }
            Ok(Value::Null)
        })
        .provider(MODULE, GET_STORE, store_provider())
        // The two renderers the Python app declares (task-72): one invoice
        // reads the same way there and here, and `list` draws each item
        // with it because the command returns `list[Invoice]`.
        .renderer(
            "Invoice",
            MODULE,
            "invoice_text",
            |args: Map<String, Value>| async move {
                let invoice = args.get("value").cloned().unwrap_or(Value::Null);
                Ok(json!(invoice_text(&invoice)))
            },
        )
        .renderer(
            "SummaryRow",
            MODULE,
            "summary_text",
            |args: Map<String, Value>| async move {
                let row = args.get("value").cloned().unwrap_or(Value::Null);
                Ok(json!(summary_text(&row)))
            },
        )
        .command(new_command())
        .command(list_command())
        .command(show_command())
        .command(send_command())
        .command(pay_command())
        .command(total_command())
        .command(report_command())
        .command(whoami_command())
        .command(summary_command())
        .build()
}

/// The `get_store` provider: the ledger's path, which is all a JSON crossing
/// can carry — the Python twin's `Store` object is one call away from it.
fn store_provider() -> Provider {
    Provider::new(|_: Map<String, Value>| async {
        let path = store::ledger();
        let ledger = path.display().to_string();
        Ok(Provided {
            value: json!(ledger),
            disposer: None,
        })
    })
}

/// The dependency every command that reads or writes the ledger declares.
fn store_depend() -> Depend {
    Depend::new(GET_STORE, MODULE, GET_STORE).returns("Store", &[])
}

/// Where the dependency's value crossed: the handler's half of `Depends`.
fn ledger(args: &Map<String, Value>) -> PathBuf {
    let key = format!("{MODULE}:{GET_STORE}");
    args.get(&key)
        .and_then(Value::as_str)
        .map(PathBuf::from)
        .unwrap_or_else(store::ledger)
}

/// One input, as the text it was declared to be.
fn text(args: &Map<String, Value>, key: &str) -> String {
    args.get(key)
        .and_then(Value::as_str)
        .unwrap_or_default()
        .to_string()
}

/// One input, as the number it was declared to be.
fn amount(args: &Map<String, Value>, key: &str) -> f64 {
    let value = args.get(key).and_then(Value::as_f64);
    value.unwrap_or_default()
}

/// One argument, as the invoice number it was declared to be.
fn invoice_number(args: &Map<String, Value>, key: &str) -> i64 {
    let value = args.get(key).and_then(Value::as_i64);
    value.unwrap_or_default()
}

/// `new`: add an invoice, `open` unless `--as-draft`.
fn new_command() -> Command {
    Command::new("new")
        .summary("Add an invoice, `open` unless `--as-draft`.")
        .description(
            "This command *writes*, so it takes the plan: under `--dry-run` the step \
             is recorded and its body never runs. The step text names only what the \
             caller passed in, because a dry run has no invoice to take an id from.",
        )
        .returns("Invoice | None", &["invoice.Invoice"])
        .param(Param::argument("customer").r#type("str"))
        .param(Param::argument("amount").r#type("float"))
        .param(
            Param::option("as_draft")
                .r#type("bool")
                .default(false)
                .help("Leave it in draft instead of opening it."),
        )
        .depend(store_depend())
        .handler_plan(
            MODULE,
            "new",
            |plan: Plan, args: Map<String, Value>| async move {
                let path = ledger(&args);
                let customer = text(&args, "customer");
                let total = amount(&args, "amount");
                let draft = args.get("as_draft").and_then(Value::as_bool);
                let draft = draft.unwrap_or(false);
                let state = if draft { "draft" } else { "open" };
                let step = format!("add an invoice for {customer} ({total:.2}), {state}");
                // One step for the whole action, which is also the truth: an
                // invoice is written once, in the state it was asked for.
                let write = || -> Result<Invoice, Failure> {
                    let invoice = store::add(&path, &customer, total)?;
                    if draft {
                        return Ok(invoice);
                    }
                    store::move_to(&path, invoice.id, "open")
                };
                // `None` in a dry run: the step was recorded, nothing was
                // written.
                let added = plan.step(step, write).transpose()?;
                Ok(record(added))
            },
        )
}

/// `list`: every invoice, or every invoice of one state.
fn list_command() -> Command {
    Command::new("list")
        .summary("Every invoice, or every invoice of one state.")
        .returns("list[Invoice]", &["invoice.Invoice"])
        .param(
            Param::option("state")
                .r#type("str | None")
                .default(Value::Null)
                .help("Only invoices that are draft, open, paid."),
        )
        .depend(store_depend())
        .handler(MODULE, "list", |args: Map<String, Value>| async move {
            let path = ledger(&args);
            let state = args.get("state").and_then(Value::as_str);
            let state = state.map(str::to_string);
            let invoices = store::all(&path, state.as_deref())?;
            let records: Vec<Value> = invoices.iter().map(Invoice::record).collect();
            Ok(json!(records))
        })
}

/// `show`: one invoice, by number.
fn show_command() -> Command {
    Command::new("show")
        .summary("One invoice, by number.")
        .returns("Invoice", &["invoice.Invoice"])
        .param(Param::argument("number").r#type("int"))
        .depend(store_depend())
        .handler(MODULE, "show", |args: Map<String, Value>| async move {
            let path = ledger(&args);
            let number = invoice_number(&args, "number");
            Ok(store::get(&path, number)?.record())
        })
}

/// `send`: draft to open.
fn send_command() -> Command {
    Command::new("send")
        .summary("Send an invoice: draft to open.")
        .returns("Invoice | None", &["invoice.Invoice"])
        .param(Param::argument("number").r#type("int"))
        .depend(store_depend())
        .handler_plan(
            MODULE,
            "send",
            |plan: Plan, args: Map<String, Value>| async move {
                let path = ledger(&args);
                let number = invoice_number(&args, "number");
                let step = format!("send invoice {number}");
                let write = || store::move_to(&path, number, "open");
                let sent = plan.step(step, write).transpose()?;
                Ok(record(sent))
            },
        )
}

/// `pay`: open to paid.
fn pay_command() -> Command {
    Command::new("pay")
        .summary("Record that an invoice was paid: open to paid.")
        .returns("Invoice | None", &["invoice.Invoice"])
        .param(Param::argument("number").r#type("int"))
        .depend(store_depend())
        .handler_plan(
            MODULE,
            "pay",
            |plan: Plan, args: Map<String, Value>| async move {
                let path = ledger(&args);
                let number = invoice_number(&args, "number");
                let step = format!("mark invoice {number} paid");
                let write = || store::move_to(&path, number, "paid");
                let settled = plan.step(step, write).transpose()?;
                Ok(record(settled))
            },
        )
}

/// `total`: what the ledger adds up to, by state.
///
/// A state with nothing in it answers with the integer zero, exactly as
/// Python's `sum([])` does — the one place where `0` and `0.0` print
/// differently and the record is the framework's to write.
fn total_command() -> Command {
    Command::new("total")
        .summary("What the ledger adds up to, by state.")
        .returns("dict[str, Any]", &[])
        .depend(store_depend())
        .handler(MODULE, "total", |args: Map<String, Value>| async move {
            let path = ledger(&args);
            let invoices = store::all(&path, None)?;
            let total = |state: &str| {
                let amounts: Vec<f64> = invoices
                    .iter()
                    .filter(|invoice| invoice.state == state)
                    .map(|invoice| invoice.amount)
                    .collect();
                if amounts.is_empty() {
                    json!(0)
                } else {
                    json!(amounts.iter().sum::<f64>())
                }
            };
            Ok(json!({
                "invoices": invoices.len(),
                "total_draft": total("draft"),
                "total_open": total("open"),
                "total_paid": total("paid"),
            }))
        })
}

/// `report`: a row per customer, as the framework lays a row out.
fn report_command() -> Command {
    Command::new("report")
        .summary("A row per customer, as the framework lays a row out.")
        .returns("list[dict[str, Any]]", &[])
        .depend(store_depend())
        .handler(MODULE, "report", |args: Map<String, Value>| async move {
            let path = ledger(&args);
            Ok(json!(rows(&store::all(&path, None)?)))
        })
}

/// `summary`: the same rows, printed through the table the facade owns
/// instead of the template the Python twin renders them with.
fn summary_command() -> Command {
    Command::new("summary")
        .summary("What each customer owes, one row per customer.")
        .description(
            "The Python twin renders these rows with a Jinja template of the app's \
             own. The Rust facade has no templates and no renderers yet, so this \
             prints them the way `report` does.",
        )
        .returns("list[SummaryRow]", &["invoice.SummaryRow"])
        .depend(store_depend())
        .handler(MODULE, "summary", |args: Map<String, Value>| async move {
            let path = ledger(&args);
            Ok(json!(rows(&store::all(&path, None)?)))
        })
}

/// `whoami`: who the token says you are. The token never appears in the
/// output — only how long it is.
fn whoami_command() -> Command {
    Command::new("whoami")
        .summary("Who the token says you are.")
        .returns("dict[str, str]", &[])
        .param(
            Param::option("token")
                .r#type("str")
                .secret()
                .env("INVOICE_TOKEN")
                .required(true)
                .help("The API token."),
        )
        .handler(MODULE, "whoami", |args: Map<String, Value>| async move {
            let token = text(&args, "token");
            Ok(json!({
                "user": "demo",
                "token_length": token.chars().count().to_string(),
            }))
        })
}

/// The rows both `report` and `summary` are made of: one per customer, in
/// the order the ledger first names them.
fn rows(invoices: &[Invoice]) -> Vec<Value> {
    let mut rows: Vec<(String, i64, f64)> = Vec::new();
    for invoice in invoices {
        match rows
            .iter()
            .position(|(customer, _, _)| customer == &invoice.customer)
        {
            Some(index) => {
                rows[index].1 += 1;
                rows[index].2 += invoice.amount;
            }
            None => rows.push((invoice.customer.clone(), 1, invoice.amount)),
        }
    }
    rows.into_iter()
        .map(|(customer, count, amount)| {
            json!({
                "customer": customer,
                "count": count,
                "amount": amount,
            })
        })
        .collect()
}
