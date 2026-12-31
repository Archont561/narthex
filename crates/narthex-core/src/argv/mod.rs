//! Tokenizing and binding (task-31): the argv grammar of doc-18 in Rust.
//!
//! The stage takes a line the way the user typed it and an IR tree that
//! builds, and answers with the command the line names: its values, where
//! each one came from (`argv`, `env` or `default`), the root flags, or a
//! refusal. The halves are the ones the Python reference splits them into:
//! `walk` finds the node, `rewrite` prepares the command's tokens, `parsing`
//! gives them to a judge of what the command accepts, and `bind` runs the
//! argv/env/default precedence of doc-18 §6 over what came back.
//!
//! Every message here is the Python implementation's message, byte for byte;
//! `suggest` is difflib's own rule for "did you mean".

mod annotation;
mod bind;
pub(crate) mod convert;
mod cursor;
pub(crate) mod parsing;
mod suggest;
mod token;
mod vocab;
mod walk;

use std::fmt;

pub use annotation::ConversionType;
pub use bind::{
    Bound, Inspection, Options, Origin, Outcome, Source, bind, bind_with, inspect_with,
};
pub use cursor::{Cursor, CursorKind, cursor};
pub use token::{is_option, partition};
pub use walk::{Nav, Walk, options_in, walk};

// The pipeline continues the binder's loop and spells a prompt label the
// way the reference does; both halves live in this module.
pub(crate) use bind::{Supply, supply_with};
pub(crate) use vocab::humanize;

/// A line the grammar refuses, with the message it refuses with.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Refusal {
    message: String,
}

impl Refusal {
    /// One refusal, in its own words.
    pub fn new(message: impl Into<String>) -> Refusal {
        Refusal {
            message: message.into(),
        }
    }

    /// The message, as the fixtures pin it.
    pub fn message(&self) -> &str {
        &self.message
    }
}

impl fmt::Display for Refusal {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.message)
    }
}

impl std::error::Error for Refusal {}
