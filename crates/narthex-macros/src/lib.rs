//! The proc-macros for narthex (decision-28, task-36).
//!
//! `#[app]`, `#[command]` and the rest land here, expanding to the builder
//! API of task-35. Until then the crate is the member that makes the
//! published set complete -- a proc-macro crate the gate builds and tests,
//! re-exported by the `narthex` metacrate.

#[cfg(test)]
mod tests {
    #[test]
    fn the_macros_crate_carries_the_workspace_version() {
        assert_eq!(env!("CARGO_PKG_VERSION"), "0.2.0");
    }
}
