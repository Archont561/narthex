//! Command declarations owned by the tools command edge.
//!
//! The builder-based `declare` helper remains as an authoring example but is
//! not mounted as an additional public command. The installed toolkit itself
//! is macro-declared in the composition root.

use narthex::{Command, argument, option};

use crate::{providers, settings};

/// Declare the builder-based parameter-macro example.
pub fn declare(module: &str) -> Command {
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
            providers::declare(text, count)
        })
}
