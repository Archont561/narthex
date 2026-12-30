//! The `cargo-narthex` command as a crate (task-68).
//!
//! This binary provides the Cargo subcommand `cargo narthex`. It deliberately
//! does not install a direct Rust `narthex` command; the Python tools
//! distribution retains ownership of that console script.

use std::process::ExitCode;

fn main() -> ExitCode {
    cargo_narthex::run()
}
