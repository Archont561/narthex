//! The narthex facade (decision-28): the one crate a Rust author names.
//!
//! It re-exports the engine (`narthex_core`) and the attribute macros
//! (`narthex_macros`) the way `serde` is serde_core plus serde_derive,
//! and owns the authoring surface of task-35: [`App::builder`] assembles
//! an app, [`Application`] is what a macro's expansion implements, and —
//! behind the `cli` feature — [`run`] puts one on this process's line and
//! answers with its [`std::process::ExitCode`]. The feature boundary is
//! drawn where `run` is born (doc-30 §4): `default-features = false`
//! carries the library surface (IR, builder, Host) with no runner in it.

// A `Failure` travels by value through every Result a body answers with
// — the same reason narthex-core allows it crate-wide.
#![allow(clippy::result_large_err)]

pub use narthex_core::*;

#[cfg(feature = "macros")]
// Empty until task-36 puts the macros there: a glob that brings in
// nothing trips `unused_imports` under `-D warnings`, so the facade's
// half of the contract carries an explicit allow until then.
#[allow(unused_imports)]
pub use narthex_macros::*;

mod app;
#[cfg(feature = "cli")]
mod cli;

pub use crate::app::{App, Application, Body, Builder, Command, Depend, Param, Produces, Provider};
#[cfg(feature = "cli")]
pub use cli::{Line, Native, run, run_with};
pub use narthex_core::pipeline::Report;

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_metacrate_reexports_the_engine() {
        assert_eq!(core_version(), env!("CARGO_PKG_VERSION"));
    }
}
