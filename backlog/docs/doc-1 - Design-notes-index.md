---
id: doc-1
title: Design notes index
type: readme
created_date: '2026-12-03T22:58:34Z'
updated_date: '2026-12-30T15:00:50Z'
---

# Design notes index

The framework is called **narthex**. The repository is the monorepo `Archont561/narthex`.

## Documents

The numbered notes below share one header format: YAML front matter (`id`, `title`, and
`type`; recorded dates are optional as a pair), followed immediately by an H1 that matches
`title`. Crossgrain checks the filename, ID, title, and heading together.

| ID | Title | Type |
| --- | --- | --- |
| [doc-2](doc-2%20-%20First-Python-and-Rust-CLI-libraries-plan.md) | First Python and Rust CLI libraries: plan | guide |
| [doc-3](doc-3%20-%20Roadmap.md) | Roadmap | guide |
| [doc-4](doc-4%20-%20Build-facets-and-profiles.md) | Build facets and profiles | specification |
| [doc-5](doc-5%20-%20Ports-and-adapters.md) | Ports and adapters | specification |
| [doc-6](doc-6%20-%20TUI-component-model.md) | TUI component model | specification |
| [doc-7](doc-7%20-%20Events-and-workflows.md) | Events and workflows | specification |
| [doc-8](doc-8%20-%20Astro-integration.md) | Astro integration | guide |
| [doc-9](doc-9%20-%20Observability-and-OpenTelemetry.md) | Observability and OpenTelemetry | specification |
| [doc-10](doc-10%20-%20Transports-and-capabilities.md) | Transports and capabilities | specification |
| [doc-11](doc-11%20-%20Naming-analysis-narthex.md) | Naming analysis: narthex | other |
| [doc-12](doc-12%20-%20clifacet-review-and-feature-proposals.md) | clifacet review and feature proposals | other |
| [doc-13](doc-13%20-%20One-Rust-runtime-three-authoring-experiences.md) | One Rust runtime, three authoring experiences | specification |
| [doc-14](doc-14%20-%20Python-authoring-with-an-HTTP-surface.md) | Python authoring, with an HTTP surface | specification |
| [doc-15](doc-15%20-%20The-toolchain-CLI-lint-check-dev-build-dropped.md) | The toolchain CLI: lint, check, dev (build dropped) | specification |
| [doc-16](doc-16%20-%20Development-plan-prototype-first-then-port.md) | Development plan: prototype first, then port | guide |
| [doc-17](doc-17%20-%20Ontology-map.md) | Ontology map | specification |
| [doc-18](doc-18%20-%20The-argv-grammar.md) | The argv grammar | specification |
| [doc-19](doc-19%20-%20The-IR-version-1.md) | The IR, version 1 | specification |
| [doc-20](doc-20%20-%20The-public-API.md) | The public API | specification |
| [doc-21](doc-21%20-%20Option-Argument-Field-three-names-one-input.md) | Option, Argument, Field: three names, one input | specification |
| [doc-22](doc-22%20-%20Streaming-a-handler-may-yield.md) | Streaming: a handler may yield | specification |
| [doc-23](doc-23%20-%20An-input-bound-to-an-environment-variable-and-where-a-value-came-from.md) | An input bound to an environment variable, and where a value came from | specification |
| [doc-24](doc-24%20-%20A-secret-is-accepted-from-the-environment-or-a-prompt-only.md) | A secret is accepted from the environment or a prompt only | decision |
| [doc-25](doc-25%20-%20Proposed-changes-since-the-declaration-refactor.md) | Proposed changes since the declaration refactor | other |
| [doc-26](doc-26%20-%20Proposed-changes-v2-one-place-for-every-declaration.md) | Proposed changes, v2: one place for every declaration | other |
| [doc-27](doc-27%20-%20Proposed-changes-v3-sharper-boundaries-same-meanings.md) | Proposed changes, v3: sharper boundaries, same meanings | other |
| [doc-28](doc-28%20-%20What-the-move-found-a-red-gate-that-said-green.md) | What the move found: a red gate that said green | other |
| [doc-29](doc-29%20-%20Scaffold-state.md) | Scaffold state | status |
| [doc-30](doc-30%20-%20Rust-authoring-parity-crates-features-and-macros.md) | Rust authoring parity: crates, features, and macros | specification |
| [doc-31](doc-31%20-%20Deduplication-moving-the-logic-to-the-Rust-core.md) | Deduplication: moving the logic to the Rust core | specification |
| [doc-32](doc-32%20-%20Rust-crates-what-to-adopt-what-to-build.md) | Rust crates: what to adopt, what to build | guide |
| [doc-33](doc-33%20-%20CLI-project-and-source-layout-model.md) | CLI project and source-layout model | guide |

## Provenance

Documents 12–17 were written before the name was settled and used the placeholder `forge`.
They moved here from the workspace root and were renamed to `narthex` on 2026-12-03;
doc-11 and decision-4 record the naming analysis and decision.

Documents 21–28 came from the flat tree and retain provenance comments in their bodies.
Tasks and drafts that use a note identify it by its stable document ID. Doc-29 is the
repository automation snapshot; it follows the same numbered-document format as the design
notes so the whole backlog has one index and one title convention.
