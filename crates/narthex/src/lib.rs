//! The narthex facade (decision-28).
//!
//! A Rust author depends on this crate alone: it re-exports the engine
//! (`narthex_core`) and the attribute macros (`narthex_macros`) the way
//! `serde` is serde_core plus serde_derive, and the builder API of task-35
//! is where the surface of its own grows.

pub use narthex_core::*;
// Empty until task-36 puts the macros there: a glob that brings in
// nothing trips `unused_imports` under `-D warnings`, so the facade's
// half of the contract carries an explicit allow until then.
#[allow(unused_imports)]
pub use narthex_macros::*;

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_metacrate_reexports_the_engine() {
        assert_eq!(core_version(), env!("CARGO_PKG_VERSION"));
    }
}
