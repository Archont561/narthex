---
id: m-5
title: "M5 Python and Rust feature parity"
---

# Description

Define and verify the parity boundary between the Python and Rust implementations.
This milestone is complete only when every proposed shared feature works in both
implementations and the Python runtime executes through the private `narthex-py`
crate. Publishing a Rust crate, or setting `publish = true`, is not evidence of
parity.

# Proposed functionality in both

- [x] Record a feature matrix for the proposed runtime and developer-tools
  surfaces: declaration and execution, arguments, options, dependencies and
  hooks, IR and manifests, help and errors, output, settings, shell and
  completion, agents and MCP, project loading and scaffolding, client
  generation, and testing and dry-run behavior.
- [x] Demonstrate every shared matrix row in both Python and Rust with
  executable tests. No shared row remains merely planned, unimplemented, or
  untested. The five `python_host` rows are explicitly Python-owned and are not
  counted as completed Rust implementations.
- [x] Run the same conformance scenarios through both implementations and
  compare exit codes, records, stdout, stderr, trace, and IR/document output.
  Resolve every shared difference; any intentional language-specific difference
  must have an explicit owner and decision reference.
- [x] Preserve decision-28's boundary: Python reflection and Python-shaped I/O
  remain Python-side or cross the Host SPI; Rust does not reimplement Python
  typing semantics.

# Python uses the private Rust engine

- [x] Keep `crates/narthex-py` at `publish = false`. It is not published to
  crates.io; its native extension is delivered through the Python wheel.
- [x] Build and load the native extension through maturin, and route the Python
  `narthex` runtime and `narthex-tools` entry points through
  `narthex_native.run` and the Rust `narthex-core` pipeline. An integration test
  must prove that the Rust engine actually executes, not merely that the crate
  is imported.
- [x] Verify the Python Host's `call`, `provide`, and `ask` crossings, including
  async provider and future draining and Python exception to `Failure` mapping.
- [x] Use the same Rust-backed path for `App.run`, `narthex.testing.run`, and the
  console entry points. Remove any temporary Python fallback before completion.
- [x] Keep the Python public API and existing golden tests green while the Rust
  and Python differential suites pass.

# Completion evidence

- [x] Link the feature matrix, differential report, private-engine integration
  test, and full Python and Rust test results in this milestone.
- [x] Confirm that `narthex-py` remains private and that no shared feature is
  silently omitted because it is difficult to port.

## Evidence index

The matrix is [conformance/feature-matrix.json](<../../conformance/feature-matrix.json>):
schema 1 under decision-28, with 11 `shared` rows and 5 `python_host` rows.
The shared rows name their fixture scenario, six compared channels, owners, and
evidence. Settings, shell completion, and agents/MCP remain Python-host runtime
surfaces. Project scaffolding and client generation have separate Python
`narthex` and Rust `cargo-narthex` entry points; native implementations exist
under `crates/narthex-tools`. The tool rows record that coverage but do not
claim cross-entry-point parity. In particular, `narthex.agents.mcp` still uses
the Python `run_command` service.

The historical consolidated differential report `target/parity/final-report.json`
contains the complete pipeline and invoice reports. Its summary is **68/68
identical**: the pipeline report `target/parity/report.json` is
**22/22 identical** over `exit_code`, `records`, `stdout`, `stderr`, `trace`,
and `document` (including the real dry-run plan case), and the
invoice report `target/invoices/report.json` is **46/46 identical**.
There are no differing, stale, or unknown cases in that historical report. It
does not demonstrate native toolkit/client parity or current release evidence.

The private-engine proof was
[`packages/narthex/tests/test_native.py`](<../../packages/narthex/tests/test_native_entries.py>)
(now `test_native_entries.py`, after TASK-71 deleted the Python engine the old
file compared against), including native execution through `App.run` and
`narthex.testing.run`, the regression forbidding a Python `engine.drive`/`engine.cli`
fallback, Host crossings, async draining, and exception mapping. The tools console proof is
[`packages/narthex-tools/tests/cli/test_app.py`](<../../packages/narthex-tools/tests/cli/test_app.py>).

Historical full-suite results (not current release sign-off) are:

- Runtime: `target/full-package-native-final.log` —
  1381 passed, 2 skipped.
- Tools: `target/full-tools-native-final.log` —
  246 passed, 12 skipped.
- Repository examples/tools: `target/root-native-final.log` —
  169 passed, 1 skipped.
- Rust workspace: `target/rust-workspace-native-final2.log` —
  exit 0 across all workspace targets.
- Focused native and matrix gates: `target/native-current.log` —
  43 passed; `target/matrix-current.log` — 3 passed.

These logs and the `target/` reports are historical, ignored evidence, not
current 0.2.0 sign-off. A fresh schema-aware comparison passed 22/22 pipeline
and 46/46 invoice cases using prebuilt Rust binaries; the normal Cargo rebuild
could not download its dependencies because the registry TLS connection failed.
That comparison does not establish toolkit/client parity or current release
artifact evidence.

`crates/narthex-py/Cargo.toml` remains `publish = false`. The directories and
logs under `target/release-candidate-offline/` and
`target/release-smoke-offline-current.log` are historical 0.1.0 evidence, not
current 0.2.0 sign-off. No current cross-platform artifact or registry claim is
made here.
