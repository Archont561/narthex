---
id: doc-33
title: CLI project and source-layout model
type: guide
created_date: '2026-12-30T15:00:01Z'
updated_date: '2026-12-30T15:04:33Z'
---

# CLI project and source-layout model

## Status

This is a summary of an architecture discussion, not an accepted runtime specification or a request to rename the existing packages. The runtime API and the source layout are separate concerns.

## Runtime model versus project model

- `narthex.App` is the runtime command tree: commands, groups, inputs, hooks, settings, and execution.
- The discussion proposed a non-runtime `NarthexProject` (also considered as `NarthexToolApp` or `NarthexCliApp`) to describe `src/<app_name>/**`, including packaging, entry points, expected layout, settings, and generated files.
- The preferred ownership discussed was `narthex-tools`, because scaffolding, project checking, and doctor are tooling concerns. Runtime `narthex` should remain independent of tool-specific directory conventions.
- A static project model must be independent of the current filesystem tree. It can project required, optional, generated, and user-owned files; checking the tree against an inferred copy of itself would not validate anything.

## Current observations

- The Python `narthex-tools` package currently separates `cli/app.py`, the `cli/commands.py` registry, `cli/command_groups/`, `cli/services/`, `cli/contracts/`, and CLI-owned templates.
- The scaffold generates `__init__.py`, `__main__.py`, and an initial `cli.py`. The `narthex add` command can write a command module but deliberately leaves registration to the project.
- `doctor` currently reports interpreter and optional-package health. `check` loads an application and lints its declarations; it does not provide a general source-layout whitelist.

## Conventions discussed

- A `cli/` directory is optional. Small applications can flatten `app.py`, `settings.py`, `commands.py`, and `services.py` into the package root; larger applications can keep commands in a separate `cli/` package.
- Command modules can be explicit and registered through one composition point. Filesystem names do not themselves determine command paths; `CommandGroup` and `include`/`flatten` determine the runtime tree.
- Services implement use cases, contracts define ports and data shapes, adapters implement infrastructure, and domain code contains business entities and rules. Templates are resources consumed by services or rendering adapters, not a separate architectural layer by themselves.
- App settings can live in `settings.py` or a `settings/` package and are wired through `App(settings=Settings(Config))`. They are part of the app declaration and should be checked, not ignored.
- `__main__.py` and public `__init__.py` files can be thin generated shims. Internal package initializers may be docstring-only, while public re-exports and registration imports remain explicit.
- A target-aware doctor could report the settings model and config-file presence. An absent optional config file is not necessarily a failure; invalid settings and required layout violations belong in `check`.

## Open decisions and follow-up

- Final name and location of the static project model: top-level `project.py`/`project/`, or `domain/project.py`/`domain/project/` when projects have domain rules.
- Whether the model is code, a manifest, or both, and how much of the source layout should be enforced versus merely reported.
- Whether command registration remains explicit, whether `narthex add` updates a registry, and whether any discovery mechanism is introduced.
- How generated files are marked and how user edits are preserved.
- How `check` and `doctor` divide project validation from environment diagnostics.

Follow-up tasks reference this note and should resolve these decisions before implementation.

## Follow-up tasks

- NRX-1: Define the static NarthexProject model and ownership.
- NRX-2: Define source-layout projection and generated entry points.
- NRX-3: Add project and settings diagnostics to check and doctor.
