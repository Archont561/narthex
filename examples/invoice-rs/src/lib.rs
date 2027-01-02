//! The invoices app in Rust: `examples/invoice-py` written with macros.
//!
//! The Python twin is the reference -- nine commands, a renderer, a template,
//! hooks, a secret, a plan. This application uses the same public attribute
//! macro family as the installed tools: `#[app]`, `#[commands]`, `#[command]`,
//! parameter marks, dependencies, hooks, providers and renderers. Every
//! expansion is a builder call, so the two authoring styles share one IR and
//! one runtime.
//!
//! The app declares its own renderers (task-72), so `new`, `list`, `show`,
//! `send`, `pay` and `summary` read here exactly as they do there: the
//! pipeline asks the host for the renderer of the declared type before it
//! draws anything itself, and `list`/`summary` render per item because the
//! command returns `list[Invoice]` and `list[SummaryRow]`.
//!
//! The app declares its writes (task-72's third criterion): `new`, `send` and
//! `pay` take the plan (`#[command(plan)]`), so a `--dry-run` records the step
//! and writes nothing, and the before hook reads `plan.dry_run()` — Python's
//! `ctx.dry` — to say so. `--dry-run` runs in the harness beside every other
//! command now.

#![allow(clippy::result_large_err)]

pub mod settings;
pub mod store;

use std::path::PathBuf;

use narthex::failures::Failure;
use narthex::host::{Plan, Provided};
use narthex::serde_json::{Map, Value, json};
use narthex::{app, commands};

use crate::store::Invoice;

/// The stable public module name used by the Python-compatible IR.
pub const MODULE: &str = "invoice";

/// The app `main` runs. Its non-command declarations and all nine commands
/// are collected by the macro block below.
#[app(
    name = "invoice",
    help = "Keep a small ledger of invoices.",
    output = "rich",
    settings = crate::settings::prefs(),
    agent,
    commands
)]
pub struct Invoices;

/// Assemble the invoice application through its macro-generated trait impl.
/// Kept as the crate's original public entry point for embedders.
pub fn app() -> narthex::App {
    <Invoices as narthex::Application>::app()
}

/// How one invoice reads to a person: the text view the Python app declares
/// for its own shape, character for character.
fn draw_invoice(invoice: &Value) -> String {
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
fn draw_summary(row: &Value) -> String {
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

#[commands(module = "invoice")]
impl Invoices {
    /// Announce a dry run before any command input is requested.
    #[before(plan)]
    async fn announce(&self, plan: Plan, _args: Map<String, Value>) -> Result<Value, Failure> {
        if plan.dry_run() {
            eprintln!("(dry run: nothing will be written)");
        }
        Ok(Value::Null)
    }

    /// Say when a successful command produced no records.
    #[after]
    async fn summarise(&self, args: Map<String, Value>) -> Result<Value, Failure> {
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
    }

    /// Provide the ledger path through the same provider boundary as before.
    #[provider]
    async fn get_store(&self, _args: Map<String, Value>) -> Result<Provided, Failure> {
        let path = store::ledger();
        Ok(Provided {
            value: json!(path.display().to_string()),
            disposer: None,
        })
    }

    /// Render one invoice through the app's declared `Invoice` renderer.
    #[renderer("Invoice")]
    async fn invoice_text(&self, args: Map<String, Value>) -> Result<Value, Failure> {
        let invoice = args.get("value").cloned().unwrap_or(Value::Null);
        Ok(json!(draw_invoice(&invoice)))
    }

    /// Render one summary row through the app's declared `SummaryRow` renderer.
    #[renderer("SummaryRow")]
    async fn summary_text(&self, args: Map<String, Value>) -> Result<Value, Failure> {
        let row = args.get("value").cloned().unwrap_or(Value::Null);
        Ok(json!(draw_summary(&row)))
    }

    /// Add an invoice, `open` unless `--as-draft`.
    ///
    /// This command *writes*, so it takes the plan: under `--dry-run` the step is recorded and its body never runs. The step text names only what the caller passed in, because a dry run has no invoice to take an id from.
    #[command(
        plan,
        returns = "Invoice | None",
        qualnames = &["invoice.Invoice"],
        description = "This command *writes*, so it takes the plan: under `--dry-run` the step is recorded and its body never runs. The step text names only what the caller passed in, because a dry run has no invoice to take an id from."
    )]
    #[allow(clippy::new_ret_no_self)]
    async fn new(
        plan: Plan,
        #[argument] customer: String,
        #[argument] amount: f64,
        #[option(default = false, help = "Leave it in draft instead of opening it.")]
        as_draft: bool,
        #[depend(get_store, returns = "Store", fallback = store::ledger())] store_path: PathBuf,
    ) -> Result<Value, Failure> {
        let state = if as_draft { "draft" } else { "open" };
        let step = format!("add an invoice for {customer} ({amount:.2}), {state}");
        let write = || -> Result<Invoice, Failure> {
            let invoice = store::add(&store_path, &customer, amount)?;
            if as_draft {
                return Ok(invoice);
            }
            store::move_to(&store_path, invoice.id, "open")
        };
        let added = plan.step(step, write).transpose()?;
        Ok(record(added))
    }

    /// Every invoice, or every invoice of one state.
    #[command(
        returns = "list[Invoice]",
        qualnames = &["invoice.Invoice"]
    )]
    async fn list(
        &self,
        #[option(
            default = narthex::serde_json::Value::Null,
            help = "Only invoices that are draft, open, paid."
        )]
        state: Option<String>,
        #[depend(get_store, returns = "Store", fallback = store::ledger())] store_path: PathBuf,
    ) -> Result<Value, Failure> {
        let invoices = store::all(&store_path, state.as_deref())?;
        let records: Vec<Value> = invoices.iter().map(Invoice::record).collect();
        Ok(json!(records))
    }

    /// One invoice, by number.
    #[command(returns = "Invoice", qualnames = &["invoice.Invoice"])]
    async fn show(
        &self,
        #[argument] number: i64,
        #[depend(get_store, returns = "Store", fallback = store::ledger())] store_path: PathBuf,
    ) -> Result<Value, Failure> {
        Ok(store::get(&store_path, number)?.record())
    }

    /// Send an invoice: draft to open.
    #[command(
        plan,
        returns = "Invoice | None",
        qualnames = &["invoice.Invoice"]
    )]
    async fn send(
        &self,
        plan: Plan,
        #[argument] number: i64,
        #[depend(get_store, returns = "Store", fallback = store::ledger())] store_path: PathBuf,
    ) -> Result<Value, Failure> {
        let step = format!("send invoice {number}");
        let write = || store::move_to(&store_path, number, "open");
        let sent = plan.step(step, write).transpose()?;
        Ok(record(sent))
    }

    /// Record that an invoice was paid: open to paid.
    #[command(
        plan,
        returns = "Invoice | None",
        qualnames = &["invoice.Invoice"]
    )]
    async fn pay(
        &self,
        plan: Plan,
        #[argument] number: i64,
        #[depend(get_store, returns = "Store", fallback = store::ledger())] store_path: PathBuf,
    ) -> Result<Value, Failure> {
        let step = format!("mark invoice {number} paid");
        let write = || store::move_to(&store_path, number, "paid");
        let settled = plan.step(step, write).transpose()?;
        Ok(record(settled))
    }

    /// What the ledger adds up to, by state.
    // A state with nothing in it answers with the integer zero, exactly as
    // Python's `sum([])` does — the one place where `0` and `0.0` print
    // differently and the record is the framework's to write.
    #[command(returns = "dict[str, Any]")]
    async fn total(
        &self,
        #[depend(get_store, returns = "Store", fallback = store::ledger())] store_path: PathBuf,
    ) -> Result<Value, Failure> {
        let invoices = store::all(&store_path, None)?;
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
    }

    /// A row per customer, as the framework lays a row out.
    #[command(returns = "list[dict[str, Any]]")]
    async fn report(
        &self,
        #[depend(get_store, returns = "Store", fallback = store::ledger())] store_path: PathBuf,
    ) -> Result<Value, Failure> {
        Ok(json!(rows(&store::all(&store_path, None)?)))
    }

    /// Who the token says you are.
    // The token never appears in the output — only how long it is.
    // An agent has no way to hand a command a required secret, so this one is
    // not on the agent surface: `mcp = false` is the answer, not a defaulted
    // token (task-98).
    #[command(mcp = false, returns = "dict[str, str]")]
    async fn whoami(
        &self,
        #[option(
            secret,
            env = "INVOICE_TOKEN",
            required = true,
            help = "The API token."
        )]
        token: String,
    ) -> Result<Value, Failure> {
        Ok(json!({
            "user": "demo",
            "token_length": token.chars().count().to_string(),
        }))
    }

    /// What each customer owes, one row per customer.
    ///
    /// The Python twin renders these rows with a Jinja template of the app's own. The Rust facade has no templates and no renderers yet, so this prints them the way `report` does.
    #[command(
        returns = "list[SummaryRow]",
        qualnames = &["invoice.SummaryRow"],
        description = "The Python twin renders these rows with a Jinja template of the app's own. The Rust facade has no templates and no renderers yet, so this prints them the way `report` does."
    )]
    async fn summary(
        &self,
        #[depend(get_store, returns = "Store", fallback = store::ledger())] store_path: PathBuf,
    ) -> Result<Value, Failure> {
        Ok(json!(rows(&store::all(&store_path, None)?)))
    }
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
