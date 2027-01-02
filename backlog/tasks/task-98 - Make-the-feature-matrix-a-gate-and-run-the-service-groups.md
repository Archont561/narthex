---
id: TASK-98
title: Make the feature matrix a gate, and run the service groups
status: Done
assignee: []
created_date: '2026-12-31T00:00:00Z'
updated_date: '2027-01-02T00:00:00Z'
labels:
  - conformance
  - testing
milestone: m-8
dependencies: []
documentation:
  - backlog/docs/doc-13 - One-Rust-runtime-three-authoring-experiences.md
  - backlog/docs/doc-30 - Rust-authoring-parity-crates-features-and-macros.md
priority: high
type: testing
ordinal: 76200
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The matrix describes parity; the harness does not enforce it. Two holes:

**The ledger is one-directional.** `conformance/known-differences.json` fails
the gate when a difference stops differing, and the invoice script cannot make
`conformance/invoices/known-differences.json` stale by passing. The feature
matrix has no such rule, so a row can say `python_host` long after the native
implementation landed, or name a scenario that no longer exists. decision-29
makes the row a claim, so a claim has to be checkable.

**The script never runs the service groups.** `conformance/invoices/script.json`
holds 6 scenarios and 46 steps over commands, arguments, options, dependencies,
hooks, errors, output, dry-run, secrets and refusals -- and not one step of
`shell`, `completion`, `config` or `agents`. "Zero application-level
differences" therefore means "zero among the commands the script chose to
exercise", which is why the five `python_host` rows could stay invisible: the
only three that are services are exactly the ones the script steps around.

The work is in two halves that belong together. First, give every `python_host`
row the discipline the difference ledger already has: a named owner, a task
that will close it, and a guard that fails when the task is Done and the row has
not moved. Second, extend the script so the service groups are executed on both
faces, which is what TASK-94, TASK-95 and TASK-96 will need in order to prove
anything.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Every `python_host` row names the backlog task that will close it, and `tools/tests/test_feature_matrix.py` fails when that task is Done while the row is still `python_host`
- [x] #2 Every `scenario` and `suite` a row names resolves to something that exists, and the guard fails when one does not -- a row may not point at a scenario the harness has dropped
- [x] #3 `conformance/invoices/script.json` gains steps for the service groups: `shell completion` for each supported shell, `shell` reading piped lines, `config path` with and without a config file, and an `agents mcp` exchange over stdio, each run on both faces
- [x] #4 Each new step compares the channels the row claims -- exit code, records, stdout, stderr, trace and document -- and any difference is either closed or entered in `conformance/invoices/known-differences.json` with a reason
- [x] #5 The guards fail when the matrix is missing a row for a service group the app actually mounts, so a new service cannot arrive unclassified
- [x] #6 Both new rules are shown failing before they are shown passing: the change includes the mutation that trips each one, or a test that constructs it
<!-- AC:END -->

# Notes

The first half can land before TASK-94 to TASK-96 and should: it turns the
matrix into a to-do list that cannot quietly go stale, and it is the only part
of this milestone that holds the other three accountable.

The second half needs the implementations to compare against, so its steps will
start as entries in the invoice diff ledger and end as removals from it.

# Progress

**The matrix half is done** (criteria #1, #2, #5 and #6), in the order the
milestone needed it: the rules started failing on the rows they should.

- `conformance/feature-matrix.json` moves to schema 2 and gains a `closure` on
  every row that is not `shared`. The three service rows name the task that
  will move them (TASK-94, TASK-95, TASK-96); the two tool rows are permanent
  and say why -- there is no direct Rust `narthex` command by design, so
  entry-point parity is not a row that closes -- with a reference the guard
  resolves.
- `tools/src/narthex_repo/feature_matrix.py` holds the rules so a test can hand
  them a mutated copy: a closure whose task is `Done` while the row is still
  `python_host`, a task that no longer exists, a permanent closure with no
  reason or a reference that does not resolve, a scenario or suite the harness
  no longer runs, and a service group the packages mount without a row.
- `tools/tests/test_feature_matrix.py` keeps its four original contracts and
  adds eight, four of them mutations: each rule is shown failing before the
  clean tree is shown passing.

What remains is the second half: #3 and #4 need the service groups to run on
both faces, which is TASK-94, TASK-95 and TASK-96. Until then the script steps
would only record differences in the invoice ledger, which is what this task
exists to stop doing by accident.

**The script half is done too** (criteria #3 and #4), and it found two engine
gaps before it found its own answer.

- `conformance/invoices/script.json` carries an eighth scenario, `services`, ten
  steps: `shell completion` for each of the four shells the group names (`bash`,
  `zsh`, `fish`, `powershell`), `shell` reading two piped lines, `config path` with no
  file and again after one is planted, `config get` and `config list` reading
  it, and one `agents mcp` exchange over stdio -- `initialize`, its
  `notifications/initialized`, then `tools/call` for `invoice_total`.
- A step now says what its run starts from. `invoices_parity.py` grew two
  fields: `files`, written inside the side's own directory before the step and
  refused when a name walks out of it, and `stdin`, with a closed input for a
  step that names none. That is what makes a planted `invoice.toml` something
  the settings walk up can find, and a session or a server something a script
  can speak to.
- The run is 71 cases over eight scenarios, every one identical on both faces:
  `invoices-parity: 71 case(s) identical`. Nothing was entered in
  `conformance/invoices/known-differences.json` and nothing was left in it, so
  #4 ends where it started -- with an empty ledger and no excuse in it.
- Two differences were closed rather than recorded, because each was a real gap
  on the Rust side and not a property of the examples:
  - the reference refuses a tree whose *exposed* command needs a required
    secret, and the Rust face did not: `App::build` now asks the engine's
    `agents::problems` before it finishes the document, and a tree with one is
    the problems-only document the pipeline already reports as a startup
    failure, in the reference's own words. `crates/narthex/tests/agents.rs`
    holds both halves -- refused when exposed, buildable when the command says
    `mcp(false)` itself;
  - the command macro had no way to say `mcp`: `#[command(mcp = false)]` is now
    the builder's `.mcp(false)` at the handler, and `agent` in the `#[app]` list
    is `.agent(Agent::new())`, so `examples/invoice-rs` declares the surface its
    Python twin declares. `crates/narthex/tests/macros.rs` compares the two
    spellings the way its other parity tests do.
- The `agents skill` and `tools/list` answers are deliberately *not* steps. Both
  are projections of two hand-written declarations whose prose is their own --
  `summary` says on the Rust side what the facade cannot do yet, `new` explains
  the plan it takes -- so a byte comparison there would measure the difference
  between two doc comments, not a service. The projection itself is pinned by
  one fixture the reference writes: `tools/src/narthex_repo/agents_fixtures.py`
  produces `conformance/agents/skill.md` and `conformance/agents/tools.json`
  from the Python declaration, the `agents-fixtures-check` gate fails when those
  bytes move, and `crates/narthex/tests/agents.rs` holds the Rust face to the
  same files.
- **The three rows are not `shared` yet, and now say why.** The script compares
  four channels -- exit code, the two streams and the ledger, which is the
  records a run leaves. The other two the rows name, the document the
  declarations built and the trace of what crossed the host, are compared only
  inside the pipeline suite, which drives the two engines over one declaration.
  Nothing compares them between a Python app and a Rust binary, so
  `service.settings`, `service.shell-completion` and `service.agents-mcp` keep
  `python_host`, name `services` as the scenario that runs them, and point their
  closure at TASK-101 -- which is the measurement that would move them, and
  which the guards now hold the backlog to.
