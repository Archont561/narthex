//! The PyO3 binding crate for narthex (decision-28).
//!
//! The real surface -- `run(ir, argv, host)` and the Host SPI crossings --
//! is task-39. This module proves the toolchain: a pinned toolchain, the
//! workspace dependency set, and an abi3 extension the gate builds and
//! tests from this commit on.

#[pyo3::pymodule]
mod narthex_native {
    use pyo3::prelude::*;

    /// The extension's own version, read through the engine crate.
    #[pyfunction]
    fn version() -> String {
        narthex_core::core_version().to_string()
    }
}

#[cfg(test)]
mod tests {
    #[test]
    fn the_manifest_version_is_the_workspace_version() {
        assert_eq!(env!("CARGO_PKG_VERSION"), "0.2.0");
    }

    #[test]
    fn the_binding_reads_the_version_through_the_core() {
        assert_eq!(narthex_core::core_version(), env!("CARGO_PKG_VERSION"));
    }
}
