---
id: TASK-52
title: Scaffold typed clients from the manifest
status: Done
assignee: []
created_date: '2026-12-10T00:00:00Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - feature
milestone: m-2
dependencies:
  - TASK-50
  - TASK-51
documentation:
  - backlog/docs/doc-19 - The-IR-version-1.md
priority: medium
type: feature
ordinal: 52000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The hey-api shape: one document in, several typed clients out. `narthex clients --lang
python|typescript|rust` reads the manifest and emits a file that spawns the binary and
decodes its `--json` output. The contract is the command line, because that is narthex's
only interface.

The property worth keeping: a generated client has **no runtime dependency on narthex**.
If the framework disappeared tomorrow the client would still work.

A working spike exists outside the repository. All three targets compile and all three
were run against a live app, producing identical results:

    python      compile()                client.py
    typescript  tsc --strict --noEmit    client.ts
    rust        rustc --edition 2021     client.rs (dependency-free: hand-written Json)

Seven bugs the compile-and-run checks caught, none visible by reading the output:

- The root node's `name` is the *app*, not a word a user types: `shop invoice list` is
  `unknown command 'shop'`; the command line is `invoice list`.
- A positional is not a flag. Sending `--name Ada` is `unknown option --name`.
- TypeScript must destructure `args`; naming parameters and using the bare identifier is
  `Cannot find name`.
- A required property cannot sit in a defaulted object (`{ id: number } = {}`).
- A Rust `bool` input is a flag, not `Option<bool>`: absent and false are one word.
- `error.code` in Node's types is `string | number`.
- A machine client must ask for machine output: without `--json` the app prints a table.

Until TASK-50 and TASK-51 land this can only return `unknown`, which is why they come
first.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 `narthex clients --lang` writes one file per target into `--out`
- [x] #2 Each target compiles under its own strictest check (compile, `tsc --strict`, `rustc`)
- [x] #3 A scenario runs the generated Python client against the reference app
- [x] #4 A golden per target
- [x] #5 With `$defs`, a typed command returns its model, not `unknown`
- [x] #6 Overwrite behaviour is decided and documented: refuse, or `--force`
<!-- AC:END -->

# Reconciliation

The spike was the design; this is what landed, and where it differs.

**The command is `narthex clients`, not `narthex scaffold client`.** The question the
spike left open was whether generating a client belongs under `scaffold`, beside `new`
and `add`. It does not: `new` and `add` write *source a person then edits*, and
`clients` writes a file that says "do not edit" at the top and is deleted and
regenerated at will. Putting the two under one word would promise the wrong one. It
also reads as a sibling of `docs`, which is the other command that derives a file from
the IR rather than from the app.

**AC#1 — one file per target.** `--lang python|typescript|rust` writes
`client.py`/`client.ts`/`client.rs`. `--out` is resolved against the directory the
tool runs in, as `narthex docs --out` is. An unknown language is refused with the
three that exist, rather than exiting 0 having written nothing.

**AC#2 — each target compiles under its own strictest check.** This is a test, not a
claim: `test_python_compiles`, `test_typescript_compiles_under_strict` and
`test_rust_compiles` run `compile()`, `tsc --strict --noEmit` and
`rustc --edition 2021`. A toolchain that is absent skips its target, so a developer
without Rust can still run the suite; `pixi.toml` now names `typescript`, `nodejs` and
`rust`, because a criterion nobody checks is not a criterion.

**AC#3 — a generated client runs against a real app.** `TestThePythonClientRuns`
writes a script that runs the app, spawns the generated client against it from a
separate process and compares the decoded answers. A one-off run of all three targets
against a live app was done by hand while porting (see *Bugs the port fixed*); the
suite keeps the Python one because the other two already have to compile.

**AC#4 — a golden per target.** `tests/golden/clients/cafe.{py,ts,rs}`, compared byte
for byte, with `--update-goldens` to re-bake. Goldens are excluded from `ruff format`
(`extend-exclude`) and from the Python gates (`tools/python/_paths.py`), because a
golden is what a command wrote: formatting it would make the golden agree with the
formatter instead of with the generator.

**AC#5 — `$defs` gives a typed result.** `Invoice` becomes `Promise<Invoice>` and
`Result<Invoice, ClientError>` and a dataclass, built from the schema. A manifest
without `$defs` still generates; its results stay `Any`/`unknown`/`String`, because
`interface Invoice {}` for a model whose fields are unknown typechecks and then lies.

**AC#6 — overwrite is refused, `--force` replaces.** A generated file is a file a
person may have edited, and silently replacing it loses that. The refusal names the
file and both ways out. A scenario covers both halves, including that a refused write
leaves the file exactly as it was.

**Bugs the port fixed** (the spike's seven, plus four more that only appeared once the
code was in the package):

- `$defs` keys are import paths (`shop.models.Invoice`), so TypeScript emitted
  `interface __main__.Invoice`. Fixed with `type_name()` (the last component) and
  `by_identifier()`, and the *lookup* is now exact: the IR's `returns.qualnames`
  carries the import path, so a model is found by the name it is filed under rather
  than guessed from its short name.
- Rust emitted `decode_Vec<Invoice>`, which is not a function:
  `comparison operators cannot be chained`. `rust_decoder()` now names the shape.
- Every generated Python method had `def count(self, )` — the spike's join left a
  trailing comma.
- `types.py` shadowed the standard library's `types` module, which broke
  `import pathlib` from inside that directory. It is `schema.py`.

**Not done, and deliberately:** the generator reads the *document* only. There is no
"generate from the app object" path, no incremental regeneration, and no attempt to
preserve hand edits inside a generated file. Each of those is a different product
decision and would be a task of its own.
