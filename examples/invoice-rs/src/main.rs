//! The `invoice` command: the app on this process's line, the way
//! `examples/invoice-py`'s console script puts it on Python's.

use std::process::ExitCode;

fn main() -> ExitCode {
    narthex::run::<invoice_rs::Invoices>()
}
