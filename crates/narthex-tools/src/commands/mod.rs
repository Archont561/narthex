//! Command declarations owned by the tools command edge.
//!
//! Attribute-macro declarations remain in the composition root where they
//! dogfood the public authoring API. This module owns the declarative command
//! and receives its source module from that root, keeping IR metadata stable.

use narthex::{Command, argument, option};

use crate::settings;

/// Declare the builder-based parameter-macro example.
pub(crate) fn declare(module: &str) -> Command {
    Command::new("declare")
        .summary("Demonstrate declarative parameter macros.")
        .param(option!(
            "count",
            r#type = "int",
            default = settings::DEFAULT_COUNT
        ))
        .param(argument!("text", "str"))
        .handler(module, "declare", |args| async move {
            let text = narthex::arg::<String>(&args, "text")?;
            let count = narthex::arg::<u32>(&args, "count")?;
            crate::providers::declare(text, count)
        })
}
