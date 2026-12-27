//! Rendering: a value as the bytes an app asked for (task-33).
//!
//! The plain view, the records view of tab-separated output, and one compact
//! JSON document -- with the canonical formatters of decision-10 between
//! them: floats, moments, durations, and the shared cell table of display
//! width. The reference's goldens under ``tests/fixtures/render`` and
//! ``tests/fixtures/format`` are the byte-for-byte contract; what stays
//! Python (the Rich output, the reflection of a model) is named in
//! doc-31's move table and is not here.

pub mod format;
pub mod json;
pub mod plain;
pub mod tsv;
pub mod value;
pub mod width_table;
