//! Rendering: a value as the bytes an app asked for (task-33).
//!
//! The plain view, the records view of tab-separated output, and one compact
//! JSON document -- with the canonical formatters of decision-10 between
//! them: floats, moments, durations, and the shared cell table of display
//! width. The reference's goldens under ``tests/fixtures/render`` and
//! ``tests/fixtures/format`` are the byte-for-byte contract; what stays
//! Python (the reflection of a model) is named in doc-31's move table and is
//! not here; the Rich drawing used to be, and `rich` is the port of it
//! (task-74).

pub mod format;
pub mod json;
pub mod plain;
pub mod rich;
pub mod tsv;
pub mod value;
pub mod width_table;

/// Which layout an app's human-readable output is drawn with: the
/// reference's `Output` port, which an app chooses when it is built.
///
/// The reference defaults to rich when the extra is installed; Rust has no
/// such conditional, so the plain layout is the default and an app that
/// wants the rich one asks for it -- the same choice `App(...,
/// output=RichOutput())` makes there.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum Layout {
    /// `output/plain.py`: the borderless grid and the indented failure.
    #[default]
    Plain,
    /// `output/rich.py`: the box table and the tree (task-74).
    Rich,
}
