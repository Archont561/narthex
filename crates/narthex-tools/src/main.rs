//! The `narthex` command as a crate (task-68).
//!
//! This binary mirrors the console script `packages/narthex-tools` ships and
//! is written as a consumer of the public `narthex` surface, never of
//! `narthex-core` directly. The declarative entry macro spells the same
//! `narthex::run::<ToolsApp>()` runner as the handwritten function did.

// A `Failure` travels by value through the public handler API.
#![allow(clippy::result_large_err)]

mod app;

use app::ToolsApp;

narthex::cli_main!(ToolsApp);
