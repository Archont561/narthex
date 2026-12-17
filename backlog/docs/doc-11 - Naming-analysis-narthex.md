---
id: doc-11
title: 'Naming analysis: narthex'
type: other
created_date: '2026-12-03T22:58:46Z'
updated_date: '2026-12-03T22:58:46Z'
---

# Naming analysis: narthex

The name `narthex` was checked on 2026-12-03 and adopted as the base name for the repository and every package. The monorepo is `Archont561/narthex`.

## 1. Availability

Status checks are unauthenticated HTTP status passes only; they do not prove publishability, and they do not cover reserved names, squatters or trademarks.

| Surface | Result |
| --- | --- |
| crates.io | `narthex` is free, and so are `narthex-core`, `-ir`, `-macros`, `-py`, `-cli`, `-wasm`, `-telemetry`, `-runtime`, `-derive`. Two unrelated crates use the prefix: `narthex_web_app` and `narthex_engine_trait` |
| PyPI | `narthex`, `narthex-cli` and `narthex-core` are free |
| npm | `narthex`, `narthexjs`, `narthex.js`, `narthex-cli` and `narthex-core` are free; `@narthex/*` returned 404, but the scope itself is unconfirmed because npm's account pages block automated checks |
| GitHub accounts | `narthex` is a user account from 2016 with no repositories; `narthex-dev` is an organisation created in June 2026 with no repositories. Also taken: `narthexdev`, `narthex-app`, `getnarthex`. Free: `narthex-labs`, `narthex-oss`, `narthex-org`, `narthex-framework`, `narthex-cli`, `narthex-tools`, `narthex-io`, `narthex-sh`, `narthex-rs`, `narthex-py`, `narthex-ts`, `narthex-astro`, `narthexhq`, `narthex-project`, `narthexjs` |
| GitHub repository | `Archont561/narthex` returned 404 on 2026-12-03, so it has to be created (or it is private) |
| Domains | Taken: `.com`, `.org`, `.net`, `.dev`, `.app`, `.run`, `.xyz`. Free: `.tools`, `.software`, `.build`, `.team`, `.work`, `.ing`. `.io`, `.sh` and `.rs` have no DNS answers, which suggests they are free but is not proof |

`forge` is taken on crates.io, PyPI and npm. Earlier free-on-all-three candidates were `triune`, `trunnion`, `turnbuckle`, `limbeck`, `calcine` and `narthex`.

## 2. Existing uses

There are 34 GitHub repositories named narthex. The visible one is a Unix command-line dictionary generator for password recovery, with 214 stars and subcommands such as `nwiz` and `nhance` (<https://github.com/MichaelDim02/Narthex>). The others are small: a MarkLogic front-end (`jmakeig/narthex`), a Claude Code prompt-injection hook (`fitz2882/narthex`), dataset processing, a Prometheus discovery manager. Outside software, `narthex.com` is an active church real-estate business and Narthex Press is a liturgical publisher. A general search found no software trademark, but a clearance search in classes 9 and 42 is still to do.

## 3. Fit

The narthex is the entrance hall between the doors and the nave. The Greek word means giant fennel, whose stalks made the lattice screens of the early vestibule. The mapping:

- **doors** → the transports (CLI, HTTP, MCP, events, workers);
- **lattice screen** → policy and middleware deciding admission, which is "refuse rather than downgrade";
- **outer and inner narthex** → the launcher with the manifest and the host runtime;
- **nave** → handlers and domain logic.

A neutral tagline such as "the threshold for your commands" keeps it from sounding pious.

As a CLI name it reads well: `narthex lint`, `narthex check`, `narthex build`, `narthex dev`, `narthex explain`, `narthex doctor`. It is seven letters with a unique `nar` prefix, and it works as `cargo narthex`, `npx narthex` and a Python console script. The costs are the `th` + `x` ending, which is easy to misspell, no natural abbreviation, and search results that will mix in the existing Narthex CLI.

`triune` means threefold, and the design now has four bindings plus an Astro integration and worker targets, so `narthex` scales better.

## 4. Rename map

| Placeholder | Becomes | Note |
| --- | --- | --- |
| `forge` CLI | `narthex` | binary, man page, completions, `cargo-narthex` |
| `forge` crate | `narthex` | plus the `narthex-*` family |
| `forge` on PyPI | `narthex` | wheel and console script |
| `@forge/*` | `@narthex/*` | npm scope must be claimed |
| `forge.toml` | `narthex.toml` | toolchain config |
| `.forge/` | `.narthex/` | generated IR, client, journal |
| `FORGE_*` | `NARTHEX_*` | environment prefix |
| `# forge: ignore[RULE]` | `# narthex: ignore[RULE]` | lint suppression |
| `forge.*` attributes | `narthex.*` | OTel namespace; dashboards depend on it |
| `forge.parse`, `forge.loader {name}` | `narthex.*` | span names |
| `forge.command.duration` | `narthex.command.duration` | metric |
| `forge_proto` | `narthex_proto` | prototype package |

The OTel namespace, the suppression comment, the environment prefix and the config file name are painful to change later, so they are fixed before anything is published. Lowercase `narthex` everywhere, as with `cargo` or `npm`; capitalise only in a logo.

## 5. Decision

Accepted on 2026-12-03: `narthex` is the base name for the repository and all packages.

- Repository: `Archont561/narthex`, a monorepo.
- Binary and toolchain CLI: `narthex`.
- Rust crates: `narthex`, `narthex-core`, `narthex-macros`, later `narthex-py`.
- Python package: `narthex` on PyPI.
- npm scope: `@narthex/*` when the TypeScript face exists.

Before publishing: create the repository, reserve the package names, and run the trademark search.
