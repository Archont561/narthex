# narthex-macros

The attribute macros a Rust author writes, expanding to the builder API of the
`narthex` facade.

- `#[app]` assembles the application and implements `Application`. It accepts
  `name`, `version`, `help`, `output = "plain"` or `"rich"`, `commands`, and an
  optional `on_build` callback for composition-root registration.
- `#[commands]` with `#[command]` reads a method's signature: `#[argument]` and
  `#[option]` mark CLI inputs, `#[depend(provider)]` declares and injects a
  provider dependency, and the doc comment becomes the summary (its first line)
  and description (the rest). `#[command(plan)]` injects a leading `plan: Plan`
  parameter for commands that declare writes; it is not a CLI input.
  `name`, `summary`, `description`, `returns`, and `qualnames` carry command
  metadata, and `module` keeps a stable IR module path. A dependency may declare
  `fallback = expression` when its old handler had a local fallback.
- `#[before]`, `#[after]`, `#[provider]`, and `#[renderer("Type")]` declare the
  corresponding app-level bodies in the same command block. `#[before(plan)]`
  and `#[after(plan)]` receive the invocation plan.
- `#[derive(Schema)]` gives a custom parameter type its name in the IR.

Every expansion is builder calls, so nothing is available here that the builder
cannot say by hand — the facade's own tests assert that one app declared both
ways serialises to the same bytes. A misuse the macros can detect is refused at
the author's own span, and the compile-fail fixtures record the words.

Most authors reach these through `narthex`, which re-exports the crate behind
its `macros` feature. The installed `narthex-tools` application and the root
`examples/invoice-rs` application both dogfood this surface.

Licensed under MIT.
