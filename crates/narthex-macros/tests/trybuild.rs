//! Compile-fail fixtures for the attribute macros (task-36 AC#3): every
//! misuse the macros can detect answers with an error at the author's
//! own span, and these `.stderr` files are the words it answers in.

#[test]
fn the_attribute_macros_refuse_misuse_at_the_authors_code() {
    let t = trybuild::TestCases::new();
    t.compile_fail("tests/ui/*.rs");
}
