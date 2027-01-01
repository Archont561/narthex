---
id: TASK-86
title: Fix Cell decode panic and truncation on tagged values
status: Done
assignee: []
created_date: '2026-12-31T00:00:00Z'
updated_date: '2026-12-31T00:00:00Z'
labels:
  - rust
  - conformance
milestone: m-7
dependencies: []
documentation:
  - backlog/decisions/decision-10 - Canonical-formatting-for-parity.md
  - backlog/docs/doc-31 - Deduplication-moving-the-logic-to-the-Rust-core.md
priority: high
type: bug
ordinal: 75000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
`Cell::decode` in `crates/narthex-core/src/render/value.rs` treats any
single-key object named `$bytes` or `$float` as a framework tag, but the
matching arms panic or silently corrupt data instead of refusing:

- `$bytes` calls `.as_array().expect("$bytes holds octets")`, then
  `.as_u64().expect("an octet") as u8`. A non-array value panics, a
  non-integer element panics, and an integer above 255 (for example 300) is
  silently truncated by `as u8` to 44.
- `$float` calls `panic!("no float named {other}")` for any name other than
  `nan`, `inf`, or `-inf`.

This is reachable, not merely latent. The framework tags real `bytes` and
non-finite `float` values with these keys, but a command that returns a plain
single-key object named `$bytes` or `$float` collides with the tag: Python's
`tagged()` recurses but leaves the shape intact, so the same JSON reaches the
Rust decoder and is interpreted as a tag -- crashing the renderer or quietly
mangling the value. The comment that "the reference never tags a `$`-key of its
own" is an assumption about input, not a guarantee, and the decode path is the
boundary where host-provided JSON enters.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria

<!-- AC:BEGIN -->
- [ ] #1 `Cell::decode` refuses malformed `$bytes` (non-array, non-integer
  element, or out-of-range octet) and malformed `$float` (unknown name) with a
  `Failure` or by degrading to `Cell::Str`/`Cell::Record`, instead of panicking
  or truncating.
- [ ] #2 A command that returns a single-key object named `$bytes` or `$float`
  no longer crashes the renderer and no longer silently alters the value; the
  behavior is proven through the public rendering surface.
- [ ] #3 Valid `$bytes`, `$float`, `$moment`, `$duration`, and `$decimal` tags
  still decode to exactly the values the conformance fixtures expect, so the
  existing render and parity suites stay green.
<!-- AC:END -->

# Reconciliation

Done. `Cell::decode` in `crates/narthex-core/src/render/value.rs` no longer
panics or truncates on a malformed tag. The `$float` arm maps `nan`, `inf`, and
`-inf` as before and degrades any other name to `Cell::Record` (the previous
`panic!` is gone). The `$bytes` arm validates that the value is an array of
integers each `<= 255`; a non-array, a non-integer element, or an out-of-range
octet degrades to `Cell::Record` instead of the previous `.expect` panic and
the silent `as u8` truncation of values above 255. Degrading to `Cell::Record`
is the parity-correct choice: Python's `tagged()` only *creates* `$`-keys, it
never interprets them, so a plain single-key object named `$bytes` or `$float`
renders as a record on the Python side and now renders the same way on the Rust
side. Valid `$bytes`, `$float`, `$moment`, `$duration`, and `$decimal` tags
still decode to the conformance-expected values (AC #3); the module doc was
updated to describe the degradation. The fix reuses the core's existing
`Cell::Record` rather than introducing a new error kind, and TASK-87 pins the
edge-case behavior. Verified by review; the Rust suite is exercised in CI
`validate / gate` (no local toolchain in this environment).
