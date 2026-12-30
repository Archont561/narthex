//! Framework-free settings and defaults for the developer command line.

/// The installed package version, shared by declarations and services.
pub(crate) const VERSION: &str = env!("CARGO_PKG_VERSION");

/// The default punctuation used by the echo command.
pub(crate) const DEFAULT_PUNCTUATION: &str = "world";

/// The default count used by the declarative command example.
pub(crate) const DEFAULT_COUNT: u32 = 1;

/// The default tag used by the schema command example.
pub(crate) const DEFAULT_FILTER_TAG: &str = "default";
