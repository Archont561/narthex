//! The agent surface: what an app shows an agent (task-96).
//!
//! Three answers come out of one declaration, and the reference spells them in
//! `narthex/agents/`: which commands an agent may call ([`exposure`]), what an
//! exposed command looks like as an MCP tool ([`tool`]), and what an author
//! reads about the app ([`skill`]). All three are projections of the IR
//! document, so the two faces answer them from the same facts rather than from
//! two readings of one tree.
//!
//! What the surface is *told* about itself — the server's name and the
//! top-level names an app limits exposure to — is the app's declaration, not
//! the document's: [`Policy`] carries it.

pub mod exposure;
pub mod skill;
pub mod tool;

pub use exposure::{Target, exposed, problems, targets};
pub use skill::skill_document;
pub use tool::{DRY_RUN, tool_definition, tool_name};

/// What an app declares about its agent surface: the server's name, and the
/// top-level names exposure is narrowed to.
///
/// `Agent(name=..., expose=[...])` on the Python side declares the same two
/// facts, so a pair of apps that say the same thing here and there answer the
/// same tools and the same document.
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct Policy {
    /// The name the skill document's frontmatter carries, or the app's own.
    pub name: Option<String>,
    /// The top-level names exposure is narrowed to; `None` exposes everything
    /// nothing nearer hides.
    pub expose: Option<Vec<String>>,
}

impl Policy {
    /// The policy of an app that declares an agent surface and nothing more.
    #[must_use]
    pub fn new() -> Policy {
        Policy::default()
    }

    /// The document's name: the one this policy declares, or the app's.
    #[must_use]
    pub fn name_of<'a>(&'a self, app: &'a str) -> &'a str {
        self.name.as_deref().unwrap_or(app)
    }

    /// Narrow exposure to the top-level names listed.
    #[must_use]
    pub fn expose<I, S>(mut self, names: I) -> Policy
    where
        I: IntoIterator<Item = S>,
        S: Into<String>,
    {
        self.expose = Some(names.into_iter().map(Into::into).collect());
        self
    }

    /// Declare the server's name.
    #[must_use]
    pub fn named(mut self, name: impl Into<String>) -> Policy {
        self.name = Some(name.into());
        self
    }
}
