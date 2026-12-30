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

- [ ] Record a feature matrix for the proposed runtime and developer-tools
  surfaces: declaration and execution, arguments, options, dependencies and
  hooks, IR and manifests, help and errors, output, settings, shell and
  completion, agents and MCP, project loading and scaffolding, client
  generation, and testing and dry-run behavior.
- [ ] Demonstrate every shared matrix row in both Python and Rust with
  executable tests. No shared row may remain merely planned, unimplemented, or
  untested.
- [ ] Run the same conformance scenarios through both implementations and
  compare exit codes, records, stdout, stderr, and IR or manifest output.
  Resolve every shared difference; any intentional language-specific difference
  must have an explicit owner and decision reference.
- [ ] Preserve decision-28's boundary: Python reflection and Python-shaped I/O
  remain Python-side or cross the Host SPI; Rust does not reimplement Python
  typing semantics.

# Python uses the private Rust engine

- [ ] Keep `crates/narthex-py` at `publish = false`. It is not published to
  crates.io; its native extension is delivered through the Python wheel.
- [ ] Build and load the native extension through maturin, and route the Python
  `narthex` runtime and `narthex-tools` entry points through
  `narthex_native.run` and the Rust `narthex-core` pipeline. An integration test
  must prove that the Rust engine actually executes, not merely that the crate
  is imported.
- [ ] Verify the Python Host's `call`, `provide`, and `ask` crossings, including
  async provider and future draining and Python exception to `Failure` mapping.
- [ ] Use the same Rust-backed path for `App.run`, `narthex.testing.run`, and the
  console entry points. Remove any temporary Python fallback before completion.
- [ ] Keep the Python public API and existing golden tests green while the Rust
  and Python differential suites pass.

# Completion evidence

- [ ] Link the feature matrix, differential report, private-engine integration
  test, and full Python and Rust test results in this milestone.
- [ ] Confirm that `narthex-py` remains private and that no shared feature is
  silently omitted because it is difficult to port.
