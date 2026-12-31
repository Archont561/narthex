# conformance — run the suite as a program

The suite is a file: `crates/narthex-core/tests/fixtures/pipeline/cases.json`
carries twenty-two cases, each one an application, a command line, and the
answer Python's engine produced for it. `cargo test` replays them; this example
makes the replaying a *program*, so a reader can point it at the suite and at
their own copy of it:

```console
$ cargo run --quiet -p conformance
conformance: 22 case(s) identical

$ cargo run --quiet -p conformance -- path/to/cases.json
conformance: 22 case(s) identical
```

Five channels are compared per case — the exit code, the records, both streams,
and the trace of what crossed the host in that order — and the divergence is
named. Recorded comparisons use compact serialized JSON with model field order;
the separate Python parity harness canonicalizes keys when comparing live
answers:

```console
$ cargo run --quiet -p conformance
conformance: help-asked differs on stdout
conformance: 1 of 22 case(s) differ
```

It exits 1 when a case differs and 2 when the file cannot be read or the suite
is malformed, so it can be a step in a pipeline and not only a demonstration.

## What it is not

It is not the differential harness. `examples/conformance/src/bin/parity.rs`
runs the same suite and compares it against **Python's live answers**
(`crossgrain run parity-check`); this compares it against **the answers the
suite recorded**, which is what a consumer of the crate has: no Python, no
fixtures module, one `cargo run`.

The applications are not copied either — `crates/narthex/tests/support` is
included as a module by the shared runner, so both binaries use the same case
parsing, scripted host, and Rust execution. That is also why the suite file is
an argument rather than an `include_str!`: it lives in another crate, and a
path into another package's sources is a workspace fact, not a package one.

The recorded *document* is not compared here. It carries Python's `file`, `line`
and `source`, which a Rust author has none of (doc-19); the crate's own suite
compares the document, this example compares what a run produced.

## Its tests

```console
$ cargo test -p conformance
```

The tests cover the unmodified suite, changed recorded answers, empty and
malformed suites and case fields, unknown applications, the parity document
channel, and panic outcomes. A runner that always says "identical" would pass
the first test and prove nothing, so the changed-answer test is intentional.
