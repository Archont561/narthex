//! The PyO3 binding crate for narthex (decision-28).
//!
//! The real surface -- `run(ir, argv, host)` and the Host SPI crossings --
//! is task-39. This module proves the toolchain: a pinned toolchain, the
//! workspace dependency set, and an abi3 extension the gate builds and
//! tests from this commit on.

#[pyo3::pymodule]
mod narthex_native {
    use pyo3::prelude::*;

    /// The extension's own version, from the workspace manifest.
    #[pyfunction]
    fn version() -> String {
        env!("CARGO_PKG_VERSION").to_string()
    }
}

#[cfg(test)]
mod tests {
    #[test]
    fn the_manifest_version_is_the_workspace_version() {
        assert_eq!(env!("CARGO_PKG_VERSION"), "0.2.0");
    }
}
