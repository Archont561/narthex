//! The framework-facing types shared by the command edge and its providers.
//!
//! Keeping these aliases in one context module gives lower layers a single
//! import boundary without hiding the public runtime types from handlers.

pub(crate) use narthex::failures::Failure;
pub(crate) use narthex::serde_json::{Value, json};

/// The result returned by a tools command or one of its providers.
pub(crate) type CommandResult = Result<Value, Failure>;
