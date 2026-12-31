# narthex

A CLI framework for Rust authors, and the same app the Python API declares.

`narthex` is the metacrate: it re-exports the engine (`narthex-core`) and the
attribute macros (`narthex-macros`) as one dependency, and owns the authoring
surface. `App::builder` assembles an app out of `Command`s, `Param`s and
`Depend`encies; `run` puts one on this process's line, `run_with_args` accepts
an explicit argument vector, and `run_with` drives one through a host you
supply, which is how the tests and the worked example run it.

```rust
use narthex::failures::Failure;
use narthex::serde_json::{Value, json};
use narthex::{Application, app, commands};

#[app(name = "demo", version = "0.1.0", help = "A demo.", commands)]
struct Demo;

#[commands]
impl Demo {
    /// Say hello.
    #[command]
    async fn hello(&self, #[argument] name: String) -> Result<Value, Failure> {
        Ok(json!({ "greeting": name }))
    }
}
```

The crate documentation covers the builder, the macros and the `Host` trait,
each with an example the test suite runs. The default features are `cli` and
`macros`: `cli` exports the process entries `run` and `run_with_args`, plus
`run_with`, `Line` and `Native`; `macros` exports the attribute macros. The features are a boundary,
not a set of extras: `default-features = false` carries the library surface
(the IR, the builder, the Host trait) with neither the runner nor the macros.

Two worked examples live in the repository, and both are runnable:
[`examples/invoice-py`](../../examples/invoice-py/README.md) is the reference
app, [`examples/invoice-rs`](../../examples/invoice-rs/README.md) declares the
same ledger with this crate's attribute macros, and
[`examples/conformance`](../../examples/conformance/README.md) runs the
pipeline suite as a program.

Licensed under MIT.
