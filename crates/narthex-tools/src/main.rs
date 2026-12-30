//! The `cargo-narthex` command as a crate (task-68).
//!
//! This binary provides the Cargo subcommand `cargo narthex`. It deliberately
//! does not install a direct Rust `narthex` command; the Python tools
//! distribution retains ownership of that console script.

// A `Failure` travels by value through the public handler API.
#![allow(clippy::result_large_err)]

mod app;

use app::ToolsApp;
use std::process::ExitCode;

fn main() -> ExitCode {
    let mut argv: Vec<String> = std::env::args_os()
        .skip(1)
        .map(|arg| arg.to_string_lossy().into_owned())
        .collect();
    // Cargo passes the subcommand name as the first argument. Direct
    // `cargo-narthex` invocation does not include that dispatcher prefix.
    if argv.first().is_some_and(|arg| arg == "narthex") {
        argv.remove(0);
    }
    narthex::run_with_args::<ToolsApp>(&argv)
}
