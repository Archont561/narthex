//! Pure services behind the command-facing providers.
//!
//! These functions contain command behavior without depending on the
//! composition root, command declarations, or process adapter.

pub(crate) mod clients;
pub(crate) mod diagnostics;
pub(crate) mod ir;
pub(crate) mod process;
pub(crate) mod scaffold;

use crate::context::{CommandResult, json};
use crate::settings;

pub(crate) fn version() -> CommandResult {
    Ok(json!(settings::VERSION))
}

pub(crate) fn echo(text: String, punctuation: String) -> CommandResult {
    Ok(json!({ "text": text, "punctuation": punctuation }))
}

pub(crate) fn schema(tag: String) -> CommandResult {
    Ok(json!({ "tag": tag }))
}

pub(crate) fn declare(text: String, count: u32) -> CommandResult {
    Ok(json!({ "text": text, "count": count }))
}
