//! The IR version 1 document: the shapes it has, how it is read, how it is written.
//!
//! The document is the manifest `narthex manifest` reads and `narthex ir` writes:
//! two-space JSON with one final newline, keys in the order the Python writer puts
//! them. Reading is strict -- an unknown key, a missing required key and a value of
//! the wrong shape are each refused with the JSON path of the place they were found,
//! and the version messages are the Python reference's, byte for byte. Writing is
//! the same bytes back: a document that reads must write itself.

pub mod error;
pub mod format;
pub mod model;
pub mod read;
pub mod types;

pub use error::{JsonPath, ReadError};
pub use model::{Document, Node};
pub use read::{document, read_document};
