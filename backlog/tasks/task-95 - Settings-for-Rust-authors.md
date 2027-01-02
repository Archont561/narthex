---
id: TASK-95
title: Settings for Rust authors
status: In Progress
assignee: []
created_date: '2026-12-31T00:00:00Z'
updated_date: '2026-12-31T00:00:00Z'
labels:
  - rust
  - api
  - spec
milestone: m-8
dependencies: []
documentation:
  - backlog/docs/doc-30 - Rust-authoring-parity-crates-features-and-macros.md
  - backlog/docs/doc-13 - One-Rust-runtime-three-authoring-experiences.md
priority: medium
type: feature
ordinal: 75900
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Settings are the largest capability a Python author has and a Rust author does
not. The row is `service.settings` in
`conformance/feature-matrix.json`, classified `python_host`, and the
implementation is `packages/narthex/src/narthex/settings/`: a typed settings
class, the layering that merges defaults, a global file, a local file,
environment variables and `--set` overrides, the declared precedence between
them, secret values that never print, and a `config` group whose `path`
command, `show` command and read and write commands all read from the same
merged view.

None of that reflects over Python. It is a value model, a merge order and file
I/O, which means it ports as it stands -- the reason it has not ported is that
nobody decided it was in scope, not that it cannot be.

decision-29 decides it is in scope. What the Rust face needs is the idiomatic
spelling of the same thing: a way to declare the settings a command may use,
typed, with the same merge order and the same rendering, so that `config path`
in a Rust app prints what `config path` prints in a Python app given the same
files and environment.

The merge order is a contract between the two faces, not an implementation
detail: two apps that read the same TOML and the same environment must agree on
the winner, and a refusal must name the same source.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 The layering order is stated once, in the reference, and both faces implement it: defaults, then the global file, then the local file, then the environment, then `--set` overrides
- [ ] #2 A Rust app declares typed settings in the builder and through the macros, and a value of the wrong type is refused at startup with the same message and exit code as the Python face
- [ ] #3 A conformance step runs the same application against the same pair of config files, the same environment and the same `--set` arguments on both faces, and compares stdout, stderr, exit code and the record the command returns
- [ ] #4 Secret values are redacted everywhere on the Rust side -- help, `config show`, the IR, error messages and the manifest -- with the same canary check the Python side is held to
- [ ] #5 The `config` group is served natively, with `config path` naming the same files and the same resolution order as the Python service, and with the same behaviour when no file exists
- [ ] #6 `service.settings` leaves `python_host` in `conformance/feature-matrix.json`, or carries a reason explaining exactly which part stays Python-side and why
<!-- AC:END -->

# Progress

## The layering, in the engine

`crates/narthex-core/src/settings.rs` is the reference's
`narthex/settings/__init__.py` as a value model: `Settings` (a model, its
format, its global file, its settings) and `Setting` (a type, a default, a
secret flag, a help text), with `merge` applying the layers in the order the
reference states -- defaults, the global file, the local file, the environment,
`--set` -- and answering which layer won for every key. `discover` walks from
the working directory to the project root with the reference's three names and
its refusal when one directory holds two; `read` parses TOML with the
workspace's `toml_edit`; `write` renders values by the reference's own rules
(a string is JSON-quoted with DEL escaped, a float is Python's `repr`);
`from_file` and `from_text` are the two conversions with the reference's
messages, and `mask` is the secret rule.

Every message is the reference's, byte for byte, including
`missing required setting 'api'` with the hint that names all three ways to set
it, `two config files in <dir>: demo.toml and config.toml`, and
`<path>: setting 'workers' must be int, not str`. Fourteen unit tests hold the
order, the empty-variable rule, discovery, both refusals, masking, the written
file and the float spelling.

`toml_edit` becomes a dependency of `narthex-core` with no new package and no
new feature: the workspace already carried it as an unused dependency, so the
airlock's package set and `deny.toml` do not move -- only the edge does, which
`Cargo.lock` records in one line.

## The `config` group, answered by the host

`crates/narthex/src/settings.rs` declares the group the reference declares, byte
for byte: module `narthex.settings.commands`, the five commands filed under
`config_group.<locals>.show_path|list_settings|get_setting|set_setting|init_file`,
the same summaries, the same `--reveal`, `--scope` and `--force` fields (declared
`Field`, not `Option`, because that is what the reference writes), the same
`Literal['local', 'global']` choices and the same `get_settings` dependency --
which the native host resolves to nothing, as it resolves the shell's two.

The app that owns the group is `config`, mounted on a root that declared a model
and mounted before `shell`, which is the order the reference writes; `mcp` is
false, so no agent is ever offered it. Each body merges through the engine with
the host's facts: `Host::working_directory` and `Host::overrides` are the two
crossings this task added, and `cli::run_with` settles the run's `--set` map
from the line before anything reads it, so a session's next line carries its own.

`App::builder(..).settings(model)` is the builder spelling, and
`App::settings()` is what the host serves the group from. A document that
carries settings no longer trips the core's refusal, because
`Native::settings_in_host` now answers true when the app declared a model.

Fifteen cases in `crates/narthex/tests/config.rs` drive the five commands
through the pipeline: the document's shape and mount order, `path` with and
without a file, `list` with every layer and the mask, `--reveal`, `set` and its
order-preserving write, the dry run that writes nothing, `init` and its
conflict, `--force`, the wrong-kind refusal with the reference's words, and both
usage errors.

## What is left

- The macro spelling of a typed model (`#[settings]`), and the conformance step
  over a shared config pair on both faces, and the matrix row.
- The builder and the macro spelling of a typed model, and the startup refusal
  criterion #2 compares with the Python face.
- YAML: refused with the reference's own words (`YAML config files need
  PyYAML`), which is what a Python face without its extra says. The
  `settings-yaml` feature and its crate are a later increment, recorded in the
  matrix row rather than claimed.

# Notes

The file format follows what the app declares, the way `Settings(Model,
global_path=..., file_format="toml")` declares it on the Python side, including
the YAML path that is only available where the extra is installed. The Rust
face should reuse the codecs the engine already carries rather than add a
second decoder per format.

The refusal messages matter more than they look: a shared merge order that
fails to explain itself teaches two different lessons to two audiences.

# Dependencies

`toml_edit` (`default-features = false`, `parse`) is already the workspace's
choice for a TOML read that names the line a value failed on, and `serde_json`
already carries the IR, so JSON settings need nothing new. YAML is a decision
this task records rather than a crate it assumes: Python has YAML only where
its optional extra is installed, so the Rust face can feature-gate a YAML
crate, declare the format unsupported with a reason in the matrix row, or wait
for a user who needs it -- but it must not add the crate and call the question
answered.

Config path discovery is deliberately not a crate. The global and local paths
must match Python's, so they follow its logic rather than a platform helper's
conventions; a crate that resolves a config directory differently on one
platform would be a parity defect that only shows up on that platform.

# Decision: YAML is a feature, not a default

Recorded 2026-12-31, before the implementation starts: the Rust face supports
YAML settings behind a `settings-yaml` feature, matching the shape of Python's
optional extra rather than pretending the format is universal. A YAML crate
(`serde_norway` or `saphyr`; the choice is made when the code lands, with
`serde_norway` the default candidate because it keeps the `serde` interface the
rest of the tree already uses) enters then, through doc-32 section 6, and
`service.settings`' closure records both halves: the typed model and the TOML
and JSON formats leave `python_host`, and YAML is a feature of the Rust face
like it is an extra of the Python one.

This is why the matrix row keeps a task closure rather than a permanent one:
the row moves for the core of the feature, and the format support is documented
where a reader looks for it.
