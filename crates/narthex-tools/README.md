# narthex-tools (Rust)

The Rust developer-tools crate provides the `cargo-narthex` command. It is a
consumer of the public `narthex` authoring and runner API, so it also serves as
a living example of that API and its attribute macros.

## Install

The release workflow publishes this crate with the workspace version. Once that
release is available, install it with:

```console
$ cargo install narthex-tools
$ cargo narthex --help
```

From a checkout, run the same command without installing a registry package:

```console
$ cargo run -p narthex-tools -- --help
```

The installed binary is named `cargo-narthex`, so Cargo invokes it as
`cargo narthex`. There is deliberately no direct Rust `narthex` executable;
the Python developer-tools distribution owns that command name.

## Development

Run the crate's tests with the workspace's locked toolchain:

```console
$ cargo test --locked -p narthex-tools
```
