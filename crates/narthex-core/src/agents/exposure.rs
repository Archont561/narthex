//! Which commands an agent may call.
//!
//! Exposure is the reference's rule, in its order: a built-in command is never
//! exposed; a command's own `mcp=` wins; then the nearest group's; then the
//! app's, which narrows exposure to the top-level names it lists. A group is
//! never a tool of its own — only the commands under it are.

use crate::ir::model::{Full, Mount, Node};

use super::Policy;

/// One command in the tree, with the words that reach it and the groups above
/// it: the root app first, the nearest group last.
#[derive(Debug, Clone, PartialEq)]
pub struct Target<'a> {
    /// The path a user types, the app's own name first.
    pub path: Vec<&'a str>,
    /// The groups above the command, the root app first.
    pub ancestors: Vec<&'a Full>,
    /// The declaration behind the word.
    pub mount: &'a Mount,
}

impl Target<'_> {
    /// The word a user types for this command, app name included.
    #[must_use]
    pub fn path_text(&self) -> String {
        self.path.join(" ")
    }

    /// The name this command's tool carries: its path joined with underscores.
    #[must_use]
    pub fn tool_name(&self) -> String {
        self.path.join("_")
    }

    /// The top-level word exposure narrows on: the first word after the app's
    /// own name, or the app's name for a command declared at the root.
    fn top(&self) -> &str {
        if self.path.len() > 1 {
            self.path[1]
        } else {
            self.path[0]
        }
    }
}

/// Every command under `root`, in declaration order: each node's commands
/// before its sub-apps, and the sub-apps as they are mounted.
#[must_use]
pub fn targets(root: &Node) -> Vec<Target<'_>> {
    let mut out = Vec::new();
    collect(root, &mut Vec::new(), &mut Vec::new(), &mut out);
    out
}

fn collect<'a>(
    node: &'a Node,
    words: &mut Vec<&'a str>,
    ancestors: &mut Vec<&'a Full>,
    out: &mut Vec<Target<'a>>,
) {
    words.push(&node.name);
    let Some(full) = node.full.as_ref() else {
        words.pop();
        return;
    };
    ancestors.push(full);
    for mount in &full.commands {
        out.push(Target {
            path: words.iter().copied().chain([mount.name.as_str()]).collect(),
            ancestors: ancestors.clone(),
            mount,
        });
    }
    for child in &full.apps {
        collect(child, words, ancestors, out);
    }
    ancestors.pop();
    words.pop();
}

/// True when an agent may call the command of `target`.
#[must_use]
pub fn exposed(target: &Target<'_>, policy: &Policy) -> bool {
    let command = &target.mount.command;
    if command.builtin {
        return false;
    }
    if let Some(flag) = command.mcp {
        return flag;
    }
    for group in target.ancestors.iter().rev() {
        if let Some(flag) = group.mcp {
            return flag;
        }
    }
    match &policy.expose {
        Some(names) => names.iter().any(|name| name == target.top()),
        None => true,
    }
}

/// Every command an agent may call, in the order the tree declares them.
#[must_use]
pub fn exposed_targets<'a>(root: &'a Node, policy: &Policy) -> Vec<Target<'a>> {
    targets(root)
        .into_iter()
        .filter(|target| exposed(target, policy))
        .collect()
}

/// The declaration errors of the agent surface: two tools with one name, or an
/// exposed command that needs a secret input.
///
/// A tool whose argument is a required secret cannot be called by a client that
/// has no way to ask for it, so the app is refused at startup rather than
/// serving a tool nothing can satisfy -- the reference's own reading.
#[must_use]
pub fn problems(root: &Node, policy: &Policy) -> Vec<String> {
    let mut errors = Vec::new();
    let mut names: Vec<String> = Vec::new();
    for target in exposed_targets(root, policy) {
        let name = target.tool_name();
        if names.contains(&name) {
            errors.push(format!("agents mcp: two tools would be named '{name}'"));
        }
        names.push(name);
        for param in &target.mount.command.params {
            if param.secret && param.required {
                errors.push(format!(
                    "agents mcp: {} needs the secret input '{}' and cannot be exposed; add mcp=False to the command or give the input a default",
                    target.path_text(),
                    param.name,
                ));
            }
        }
    }
    errors
}
