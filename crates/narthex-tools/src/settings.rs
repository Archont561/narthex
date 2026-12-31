//! Framework-free settings and defaults for the developer command line.

/// The installed package version, shared by declarations and services.
pub(crate) const VERSION: &str = env!("CARGO_PKG_VERSION");

/// The default count used by the declarative command example.
pub(crate) const DEFAULT_COUNT: u32 = 1;
