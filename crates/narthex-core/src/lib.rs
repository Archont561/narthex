//! The portable engine for narthex (decision-28).
//!
//! The IR (doc-19), the manifest check and the Host SPI crossings land in
//! this crate as their tasks land; `narthex-py` binds it. Until then the
//! crate is the seam itself — a workspace member the gate builds and tests,
//! reached through `{ workspace = true }` and never a relative path.

// A `Failure` travels by value through every Result the engine answers
// with — decision-7's taxonomy is the value, and boxing it would trade
// that for a pointer at every call site.
#![allow(clippy::result_large_err)]

/// The IR document: its shapes, its strict reader, its writer, its v0 types (task-30).
pub mod ir;

/// The agent surface: which commands an agent may call, what a tool
/// looks like and what the skill document says (task-96).
pub mod agents;

/// Tokenizing and binding: the argv grammar in Rust (task-31).
pub mod argv;

pub mod failures;
pub mod help;
/// The Host SPI: `call`, `provide` and `ask` — the three body crossings a run makes (task-34).
pub mod host;
/// The pipeline: policy, DI, middleware and the pluggable executor, core-owned (task-34).
pub mod pipeline;
/// Rendering: a value as the bytes an app asked for, with the canonical formatters of decision-10 (task-33).
pub mod render;
/// Settings: one model, layered from defaults, files, the environment and `--set` (task-95).
pub mod settings;

/// JSON, as the IR and the crossings spell it (strata: the `python`
/// layer takes no registry crates of its own, so it reaches the IR's
/// JSON through here).
pub use serde_json;

/// The workspace version this crate is built from.
pub fn core_version() -> &'static str {
    env!("CARGO_PKG_VERSION")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn core_carries_the_workspace_version() {
        assert_eq!(core_version(), "0.2.0");
    }
}
