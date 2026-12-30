//! The `narthex` command as a crate (task-68).
//!
//! This binary mirrors the console script `packages/narthex-tools` ships and
//! is written as a consumer of the public `narthex` surface, never of
//! `narthex-core` directly.

mod app;

use std::process::ExitCode;

use app::ToolsApp;

fn main() -> ExitCode {
    narthex::run::<ToolsApp>()
}
