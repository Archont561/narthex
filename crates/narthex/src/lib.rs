//! The narthex facade (decision-28): the one crate a Rust author names.
//!
//! With the default features (`cli` and `macros`), it re-exports the engine
//! (`narthex_core`) and the attribute macros (`narthex_macros`) the way
//! `serde` is serde_core plus serde_derive, and owns the authoring surface
//! of task-35: [`App::builder`] assembles an app, [`Application`] is what a
//! macro's expansion implements, and `run` puts one on this process's line
//! and answers with its [`std::process::ExitCode`].
//!
//! # Feature modes
//!
//! The feature boundary is drawn where `run` is born (doc-30 §4). Default
//! features provide both modes: the `cli` feature exports `run`, `run_with`,
//! `run_with_args`, `Line`, `Native`, and the process's
//! [`std::process::ExitCode`] entry; `macros` re-exports the attribute macros.
//! With `default-features = false`, the library surface (IR, builder, and Host)
//! remains available, while the
//! runner and attribute macros are both omitted. Enable only `cli` or only
//! `macros` by name when a consumer needs one mode without the defaults.
//! `session` is the fourth mode and implies `cli`: it adds the session module,
//! the reader behind `<app> shell`, and with it the line editor that mode needs
//! (doc-32 §2). Default off, because an embedder that never opens a session
//! should not carry a terminal library; the link names the module only where
//! the feature is on, which is why it is not a link.
//!
//! # The builder
//!
//! [`App::builder`] takes the app's name and answers a [`Builder`]: a
//! [`Command`] per sub-command, a [`Param`] per input (`Param::argument`
//! for a positional, `Param::option` for a flag), a [`Depend`] per
//! dependency a [`Provider`] satisfies, and `.build()` for the [`App`] the
//! run then works from. Nothing here is a macro: the builder is the
//! surface, and the macros expand to it (doc-30 §6's embedder rule).
//!
//! ```
//! # #[cfg(feature = "cli")]
//! # fn main() {
//! use std::collections::HashMap;
//!
//! use narthex::failures::Failure;
//! use narthex::host::BufferSink;
//! use narthex::serde_json::{Value, json};
//! use narthex::{App, Command, Line, Native, Param, run_with};
//!
//! let app = App::builder("greet")
//!     .version("1.0.0")
//!     .command(
//!         Command::new("hello")
//!             .summary("Say hello.")
//!             .param(Param::argument("name").r#type("str"))
//!             .handler(module_path!(), "hello", |_args| async {
//!                 Ok::<Value, Failure>(json!({ "greeting": "hello" }))
//!             }),
//!     )
//!     .build();
//!
//! let out = BufferSink::new();
//! let err = BufferSink::new();
//! let host = Native::new(&app, &out, &err);
//! let argv = vec!["hello".to_string(), "Ada".to_string()];
//! let env = HashMap::new();
//! let report = run_with(&host, &Line { argv: &argv, env: &env });
//!
//! assert_eq!(report.exit_code, 0, "{}", err.text());
//! assert_eq!(report.records, vec![json!({ "greeting": "hello" })]);
//! # }
//! # #[cfg(not(feature = "cli"))]
//! # fn main() {}
//! ```
//!
//! # The macros
//!
//! Behind the `macros` feature, `#[app]` + `#[commands]` + `#[command]`
//! read the same declarations off a function's signature: `#[argument]`
//! and `#[option]` mark the inputs, the doc comment becomes the summary
//! (its first line) and the description (the rest), and the [`Schema`]
//! derive gives a custom parameter type its name in the IR.
//! `#[command(plan)]` injects a leading `plan: Plan` parameter for commands
//! that declare writes. `#[depend]` declares provider injection, and the
//! `#[before]`, `#[after]`, `#[provider]`, and `#[renderer]` marks declare the
//! app-level bodies in the same block. An expansion is builder calls, which is
//! why the two spellings of one app serialise to the same bytes — the crate's
//! own tests assert exactly that.
//!
//! ```
//! # #[cfg(feature = "macros")]
//! # fn main() {
//! use narthex::failures::Failure;
//! use narthex::serde_json::{Value, json};
//! use narthex::{Application, app, commands};
//!
//! #[app(name = "demo", version = "0.1.0", help = "A demo.", commands)]
//! struct Demo;
//!
//! #[commands]
//! impl Demo {
//!     /// Say hello.
//!     #[command]
//!     async fn hello(&self, #[argument] name: String) -> Result<Value, Failure> {
//!         Ok(json!({ "greeting": name }))
//!     }
//! }
//!
//! let document = <Demo as Application>::app().document().to_value();
//! assert_eq!(document["commands"][0]["name"], "hello");
//! assert_eq!(document["commands"][0]["command"]["params"][0]["name"], "name");
//! # }
//! # #[cfg(not(feature = "macros"))]
//! # fn main() {}
//! ```
//!
//! # Declarative macros
//!
//! The `macro_rules!` family in `src/macros.rs` provides expression and
//! literal-token sugar without reading Rust signatures. `cli_main!` spells
//! the process entry over [`run`]; `usage_error!`, `refused!`, `not_found!`,
//! and `conflict!` spell the corresponding [`failures::Failure`] constructors;
//! `option!` and `argument!` spell builder calls; `ir!` converts builder
//! declarations or literal objects to contract-1 JSON;
//! and `assert_run!` asserts the [`run_with`] testing seam. The underlying
//! builder and runner APIs remain usable without any of these macros.
//!
//! # The Host trait
//!
//! The core owns the pipeline; the host owns the bodies. Every piece of
//! work a run hands out crosses the [`host::Host`] trait — [`host::Host::call`] for a
//! handler or a hook, [`host::Host::provide`] for a provider, [`host::Host::ask`] for
//! a prompt — and nothing else reaches out of the engine. With `cli`, `Native`
//! is the host this crate runs with: the bodies an [`App`] registered,
//! behind those three crossings, over the streams a caller gives it, and
//! `run_with` is the seam that drives one line through it. `narthex-py`
//! implements the same trait over Python callables, which is how the two
//! authoring languages run one engine.

// A `Failure` travels by value through every Result a body answers with
// — the same reason narthex-core allows it crate-wide.
#![allow(clippy::result_large_err)]

pub use narthex_core::*;

#[cfg(feature = "macros")]
pub use narthex_macros::*;

/// The `shell` group: the completion scripts and the session (task-94). The
/// scripts and the bodies that write them need nothing but the IR, so they are
/// always compiled; the session adds the terminal editor and is behind
/// `session`.
pub mod agents;
mod app;
#[cfg(feature = "cli")]
mod cli;
mod macros;
mod schema;
pub mod settings;
pub mod shell;

pub use crate::app::{
    Answer, App, Application, Body, Builder, Command, Commands, Converter, Depend, Param, Produces,
    Provider,
};
pub use crate::macros::IntoIr;
pub use crate::schema::{FromValue, Schema, arg};
#[cfg(feature = "cli")]
pub use cli::{Line, Native, run, run_with, run_with_args};
pub use narthex_core::pipeline::Report;

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_metacrate_reexports_the_engine() {
        assert_eq!(core_version(), env!("CARGO_PKG_VERSION"));
    }
}
