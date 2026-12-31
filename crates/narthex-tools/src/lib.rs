//! The layered Rust developer-tools application.
//!
//! The library keeps the `cargo_narthex` crate name so command IR retains the
//! same source-module spelling as the original binary. The binary is a thin
//! process entry point over this library.

#![allow(clippy::result_large_err)]

mod adapters;
pub mod app;
mod commands;
mod context;
mod providers;
mod services;
mod settings;
mod target;

pub use app::ToolsApp;
/// The builder-based parameter-macro example, retained without mounting it as
/// an additional public CLI command.
pub use commands::declare;

use std::process::ExitCode;

/// Run the developer command line through the process adapter.
pub fn run() -> ExitCode {
    adapters::process::run::<ToolsApp>()
}
