//! The library-only mode: with default features disabled, authors can still
//! assemble and inspect an application's IR without the process runner.

#![cfg(not(feature = "cli"))]

use narthex::App;

#[test]
fn the_builder_and_ir_are_available_without_the_runner() {
    let app = App::builder("library").build();

    assert_eq!(app.document().node.name, "library");
    assert!(app.version().is_none());
}
