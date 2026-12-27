//! The data: a JSON file of invoices, and the operations the commands need.
//!
//! The Python twin (`examples/invoice-py/invoice/store.py`) resolves a
//! `Store` through `Depends`; here the same provider answers with the
//! ledger's *path*, because a value crossing out of a Rust provider is
//! JSON and this app keeps no state in memory either.
//!
//! The file is written the way Python's `json.dumps(..., indent=2)` writes
//! it, and read back whole: the two apps therefore keep the same file, which
//! is what lets the harness compare the ledgers and not only the streams.

use std::fs;
use std::path::{Path, PathBuf};

use narthex::failures::Failure;
use narthex::serde_json::{Value, from_str, json, to_string_pretty};

/// The states an invoice moves through, in the order it moves through them.
pub const STATES: [&str; 3] = ["draft", "open", "paid"];

/// Where the invoices live unless `INVOICE_FILE` says otherwise — the same
/// default the Python app has.
pub const DEFAULT_FILE: &str = "invoices.json";

/// The ledger this run reads and writes: the environment's file, or the
/// default in the working directory.
pub fn ledger() -> PathBuf {
    let named = std::env::var("INVOICE_FILE");
    named
        .map(PathBuf::from)
        .unwrap_or_else(|_| PathBuf::from(DEFAULT_FILE))
}

/// One invoice, as this app stores it.
#[derive(Debug, Clone, PartialEq)]
pub struct Invoice {
    /// One past the highest number the ledger had.
    pub id: i64,
    /// Who it is for.
    pub customer: String,
    /// What it is for, in the ledger's own floating point.
    pub amount: f64,
    /// Where it is in `STATES`.
    pub state: String,
}

impl Invoice {
    /// This invoice as the record the run writes: field order is the record's
    /// key order (task-33), so the two apps print it identically.
    pub fn record(&self) -> Value {
        json!({
            "id": self.id,
            "customer": self.customer,
            "amount": self.amount,
            "state": self.state,
        })
    }

    fn read(value: &Value) -> Result<Invoice, Failure> {
        let number = |key: &str| {
            let missing = || Failure::internal(format!("the ledger's invoice has no {key}"));
            value.get(key).cloned().ok_or_else(missing)
        };
        let id = number("id")?.as_i64().unwrap_or_default();
        let customer = number("customer")?;
        let amount = number("amount")?.as_f64().unwrap_or_default();
        let state = number("state")?;
        Ok(Invoice {
            id,
            customer: customer.as_str().unwrap_or_default().to_string(),
            amount,
            state: state.as_str().unwrap_or_default().to_string(),
        })
    }
}

/// Every invoice of one ledger, in the order it was written.
pub fn all(path: &Path, state: Option<&str>) -> Result<Vec<Invoice>, Failure> {
    let text = match fs::read_to_string(path) {
        Ok(text) => text,
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => return Ok(Vec::new()),
        Err(error) => {
            return Err(Failure::internal(format!(
                "cannot read {}: {error}",
                path.display()
            )));
        }
    };
    if text.trim().is_empty() {
        return Ok(Vec::new());
    }
    let value: Value = from_str(&text).map_err(|error| {
        Failure::internal(format!("{} is not a ledger: {error}", path.display()))
    })?;
    let items = value.as_array().ok_or_else(|| {
        Failure::internal(format!("{} is not a list of invoices", path.display()))
    })?;
    let mut invoices = Vec::with_capacity(items.len());
    for item in items {
        invoices.push(Invoice::read(item)?);
    }
    Ok(match state {
        None => invoices,
        Some(state) => invoices
            .into_iter()
            .filter(|invoice| invoice.state == state)
            .collect(),
    })
}

/// Write the whole ledger, creating the directory when it is somewhere new.
fn write(path: &Path, invoices: &[Invoice]) -> Result<(), Failure> {
    if let Some(parent) = path.parent() {
        if !parent.as_os_str().is_empty() {
            fs::create_dir_all(parent).map_err(|error| {
                Failure::internal(format!("cannot create {}: {error}", parent.display()))
            })?;
        }
    }
    let records: Vec<Value> = invoices.iter().map(Invoice::record).collect();
    let text = to_string_pretty(&records)
        .map_err(|error| Failure::internal(format!("cannot write the ledger: {error}")))?;
    fs::write(path, format!("{text}\n")).map_err(|error| {
        Failure::internal(format!("cannot write {}: {error}", path.display()))
    })
}

/// One invoice, or a `NotFound` that names it — exit 4, as in the other app.
pub fn get(path: &Path, number: i64) -> Result<Invoice, Failure> {
    all(path, None)?
        .into_iter()
        .find(|invoice| invoice.id == number)
        .ok_or_else(|| {
            Failure::not_found(format!("there is no invoice {number}"))
                .with_hint("run `invoice list` to see the ones there are")
        })
}

/// A new invoice in `draft`: the number is one past the highest.
pub fn add(path: &Path, customer: &str, amount: f64) -> Result<Invoice, Failure> {
    let mut invoices = all(path, None)?;
    let numbers = invoices.iter().map(|invoice| invoice.id);
    let id = numbers.max().unwrap_or(0) + 1;
    let invoice = Invoice {
        id,
        customer: customer.to_string(),
        amount,
        state: "draft".to_string(),
    };
    invoices.push(invoice.clone());
    write(path, &invoices)?;
    Ok(invoice)
}

/// How far along `STATES` a state is.
pub fn depth(state: &str) -> usize {
    let found = STATES.iter().position(|known| *known == state);
    found.unwrap_or(0)
}

/// Move one invoice to `state`; a move backwards, or one it is already in,
/// is refused with exit 5.
pub fn move_to(path: &Path, number: i64, state: &str) -> Result<Invoice, Failure> {
    let current = get(path, number)?;
    if depth(state) <= depth(&current.state) {
        let hint = if depth(state) < depth(&current.state) {
            format!("it is already past {state}")
        } else {
            format!("it is already {state}")
        };
        return Err(
            Failure::conflict(format!(
                "invoice {number} is {} and cannot move to {state}",
                current.state
            ))
            .with_hint(hint),
        );
    }
    let moved = Invoice {
        id: current.id,
        customer: current.customer,
        amount: current.amount,
        state: state.to_string(),
    };
    let mut invoices = all(path, None)?;
    for invoice in &mut invoices {
        if invoice.id == number {
            *invoice = moved.clone();
        }
    }
    write(path, &invoices)?;
    Ok(moved)
}
