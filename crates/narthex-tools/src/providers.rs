//! Command-facing providers and dependency factories.
//!
//! Commands depend on this boundary rather than importing services or
//! adapters directly. The provider functions compose the pure services with
//! the public-failure adapter while preserving the runtime handler contract.

use crate::context::CommandResult;
use crate::{adapters, services};

pub(crate) fn version() -> CommandResult {
    services::version()
}

pub(crate) fn echo(text: String, punctuation: String) -> CommandResult {
    services::echo(text, punctuation)
}

pub(crate) fn schema(tag: String) -> CommandResult {
    services::schema(tag)
}

pub(crate) fn failure(kind: String) -> CommandResult {
    adapters::failures::failure(kind)
}

pub(crate) fn declare(text: String, count: u32) -> CommandResult {
    services::declare(text, count)
}
