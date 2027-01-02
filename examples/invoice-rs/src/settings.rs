//! The invoices app's settings model: one declaration, two faces.
//!
//! `examples/invoice-py/invoice/settings.py` declares the same model for the
//! Python twin — same fields, same order, same defaults, same help, same
//! secret — so `invoice config` answers alike whichever face runs it. That is
//! what `conformance/invoices` measures: the `config` scenario.

use std::path::PathBuf;

use narthex::settings;

/// Where the global settings layer reads: `~/.config/narthex/invoice.toml`,
/// the path the Python model names.
pub fn global_path() -> PathBuf {
    let home = std::env::var_os("HOME").map_or_else(PathBuf::new, PathBuf::from);
    home.join(".config/narthex/invoice.toml")
}

/// What the ledger is read with, and what `invoice config` prints.
#[settings(format = "toml")]
pub struct Prefs {
    #[setting(default = false, help = "Verbose logging")]
    pub debug: bool,
    #[setting(default = "EUR", help = "The currency amounts are written in")]
    pub currency: String,
    #[setting(default = 4, help = "How many invoices are read at once")]
    pub workers: i64,
    #[setting(default = Vec::<String>::new(), help = "Labels every invoice carries")]
    pub tags: Vec<String>,
    #[setting(default = "", secret)]
    pub token: String,
}

/// The model of the invoices app, with the global layer at [`global_path`].
pub fn prefs() -> settings::Settings {
    Prefs::settings().global_path(global_path())
}
