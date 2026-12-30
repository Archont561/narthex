//! Translate command failure names into the runtime's public failures.

use crate::context::CommandResult;
use narthex::{conflict, not_found, refused, usage_error};

pub(crate) fn failure(kind: String) -> CommandResult {
    match kind.as_str() {
        "usage" => Err(usage_error!("usage failure")),
        "refused" => Err(refused!("refused failure")),
        "not_found" => Err(not_found!("not found failure")),
        "conflict" => Err(conflict!("conflict failure")),
        _ => Err(usage_error!("unknown failure kind: {}", kind)),
    }
}
