# narthex-macros

The attribute macros a Rust author writes, expanding to the builder API of the
`narthex` facade.

- `#[app]` assembles the application and implements `Application`.
- `#[commands]` with `#[command]` reads a method's signature: `#[argument]` and
  `#[option]` mark the inputs, and the doc comment becomes the summary (its
  first line) and the description (the rest).
- `#[derive(Schema)]` gives a custom parameter type its name in the IR.

Every expansion is builder calls, so nothing is available here that the builder
cannot say by hand — the facade's own tests assert that one app declared both
ways serialises to the same bytes. A misuse the macros can detect is refused at
the author's own span, and the compile-fail fixtures record the words.

Most authors reach these through `narthex`, which re-exports the crate behind
its `macros` feature.

Licensed under MIT.
