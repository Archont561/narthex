//! The agent surface for Rust authors (task-96): `<app> agents`.
//!
//! The reference is `packages/narthex/src/narthex/agents/`. What it declares is
//! `narthex.agents.commands`: two commands -- `mcp` and `skill` -- filed under
//! `agents_group.<locals>.*`, mounted as an app called `agents` on every root
//! that declares an agent surface, and never exposed to agents themselves.
//!
//! What differs is who answers: a Python binary runs those functions, and a
//! Rust binary files its own bodies under the same names (task-94's rule for
//! the `shell` group, task-95's for `config`). The engine in
//! [`narthex_core::agents`] projects what an agent may call, what a tool looks
//! like and what the skill document says, from the same IR both faces write, so
//! the two agree by construction rather than by two readings of one tree.
//!
//! `Agent::new()` declares the surface; [`expose`](Agent::expose) narrows it to
//! the top-level names it lists and [`named`](Agent::named) names the server.

use std::sync::{Arc, OnceLock};

use narthex_core::failures::Failure;
use narthex_core::serde_json::Value;

pub use narthex_core::agents::Policy;

pub mod server;

use crate::Depend;
use crate::app::{App, Builder, Command};

/// The module the reference files the group's bodies under.
pub const MODULE: &str = "narthex.agents.commands";

/// The reference's name for `mcp`, as the IR records it.
const SERVE_MCP: &str = "agents_group.<locals>.mcp";
/// The reference's name for `skill`.
const PRINT_SKILL: &str = "agents_group.<locals>.skill";

/// The help of the group, as the reference words it.
const AGENTS_HELP: &str = "What an agent sees of this app: the skill document and the MCP server.";

/// The `get_agent` dependency the reference declares, kept for the manifest.
fn get_agent() -> Depend {
    Depend::new("get_agent", "narthex.agents.service", "get_agent")
        .returns("AgentPort", &["narthex.agents.ports.AgentPort"])
}

/// The `get_host` dependency `mcp` declares: the streams a server run reads
/// and writes.
fn get_host() -> Depend {
    Depend::new("get_host", "narthex.runtime.context", "get_host")
        .returns("Host", &["narthex.runtime.ports.Host"])
}

/// The agent surface of an app: the server's name and, optionally, the
/// top-level names to expose.
///
/// The Rust spelling of Python's `Agent(name=None, expose=None)`, and the same
/// declaration: what it says is [`narthex_core::agents::Policy`], which is what
/// the engine projects from.
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct Agent {
    policy: Policy,
}

impl Agent {
    /// An agent surface that exposes everything nothing nearer hides.
    #[must_use]
    pub fn new() -> Agent {
        Agent::default()
    }

    /// The server's name, which the skill document's frontmatter carries; the
    /// app's own name by default.
    #[must_use]
    pub fn named(mut self, name: impl Into<String>) -> Agent {
        self.policy = self.policy.named(name);
        self
    }

    /// Narrow exposure to these top-level names, the way `Agent(expose=[...])`
    /// does: a command under another name is not exposed.
    #[must_use]
    pub fn expose<I, S>(mut self, names: I) -> Agent
    where
        I: IntoIterator<Item = S>,
        S: Into<String>,
    {
        self.policy = self.policy.expose(names);
        self
    }

    /// What this surface says, as the engine reads it.
    #[must_use]
    pub fn policy(&self) -> &Policy {
        &self.policy
    }
}

/// What the group answers from: the finished document, and the app's version
/// for the handshake.
#[derive(Debug, Clone)]
pub struct Surface {
    /// The app's own document: what both commands project from.
    pub document: narthex_core::ir::model::Document,
    /// What the app declared as its version, if anything.
    pub version: Option<String>,
}

/// The document the group answers from, filled once the root's tree is walked.
///
/// The skill document is a projection of the whole app, and the group is
/// mounted before that walk, so the group keeps a handle the assembly fills in
/// afterwards instead of a clone of a tree that is not finished yet.
pub type Archive = Arc<OnceLock<Surface>>;

/// `agents skill`: print the skill document, every exposed command on it.
fn skill(archive: Archive, policy: Policy) -> Command {
    Command::new("skill")
        .summary("Print the skill document: every exposed command, for an agent to read.")
        .returns("str", &[])
        .builtin()
        .context()
        .depend(get_agent())
        .located(MODULE, PRINT_SKILL)
        .answered(move |_host, _plan, _args| {
            let archive = archive.clone();
            let policy = policy.clone();
            Box::pin(async move {
                let surface = archive
                    .get()
                    .ok_or_else(|| Failure::internal("agents skill needs the app's document"))?;
                Ok::<Value, Failure>(Value::String(narthex_core::agents::skill_document(
                    &surface.document.node,
                    &policy,
                )))
            })
        })
}

/// `agents mcp`: serve the exposed commands as MCP tools over stdio.
///
/// The declaration is the reference's and so is the behaviour: the protocol is
/// answered on the host's own streams, one message in and one answer out.
fn mcp(archive: Archive, policy: Policy) -> Command {
    Command::new("mcp")
        .summary("Serve the exposed commands as MCP tools over stdio.")
        .context()
        .builtin()
        .depend(get_agent())
        .depend(get_host())
        .located(MODULE, SERVE_MCP)
        .answered(move |host, _plan, _args| {
            let archive = archive.clone();
            let policy = policy.clone();
            Box::pin(async move {
                let surface = archive
                    .get()
                    .ok_or_else(|| Failure::internal("agents mcp needs the app's document"))?;
                server::Server::new(&surface.document, &policy, surface.version.clone())
                    .serve(host)?;
                Ok::<Value, Failure>(Value::Null)
            })
        })
}

/// The `agents` group of an app that declared a surface: `mcp` and `skill`.
pub(crate) fn group(archive: &Archive, agent: &Agent) -> Builder {
    App::group("agents")
        .help(AGENTS_HELP)
        .command(mcp(archive.clone(), agent.policy().clone()))
        .command(skill(archive.clone(), agent.policy().clone()))
}
