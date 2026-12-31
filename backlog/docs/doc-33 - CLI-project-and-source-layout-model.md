---
id: doc-33
title: CLI project and source-layout model
type: guide
created_date: '2026-12-30T15:00:01Z'
updated_date: '2026-12-30T15:35:11Z'
---

# CLI project and source-layout model

## Status

This is a summary of an architecture discussion, not an accepted runtime specification or a request to rename the existing packages. The runtime API and the source layout are separate concerns.

## Runtime model versus project model

- `narthex.App` is the runtime command tree: commands, groups, inputs, hooks, settings, and execution.
- The discussion proposed a non-runtime `NarthexProject` (also considered as `NarthexToolApp` or `NarthexCliApp`) to describe `src/<app_name>/**`, including packaging, entry points, expected layout, settings, and generated files.
- The preferred ownership discussed was `narthex-tools`, because scaffolding, project checking, and doctor are tooling concerns. Runtime `narthex` should remain independent of tool-specific directory conventions.
- A static project model must be independent of the current filesystem tree. It can project required, optional, generated, and user-owned files; checking the tree against an inferred copy of itself would not validate anything.

## Responsibility split

The names need to be kept distinct. `narthex` is the Python library. `narthex-tools` implements the `narthex` command-line executable, and that executable is itself an application built with `narthex`. A user application built with `narthex` is a third kind of code and owns its own commands and business rules.

| Owner | Responsibilities | Explicitly not its job |
| --- | --- | --- |
| `narthex` library | Declare apps, commands, groups, inputs, hooks and renderers; build and serialize the runtime IR; execute invocations; provide native output, codecs, `AppContext`, dependency injection, settings and generic template primitives. | Know `NarthexProject`, `src/<app_name>/` conventions, scaffold files, project asset discovery or `narthex-tools` services. |
| `narthex-tools` CLI | Load and validate `NarthexProject`; inspect source layout and settings; scaffold and check projects; implement project asset loading and the project template service; wire native presentation and wrap external APIs or processes through adapters. | Declare or execute the user application's command tree, or replace the library's runtime IR and invocation engine. |
| User application | Own the composition root, command registration, context subclass, settings schema, business services, assets and output templates. | Depend on tool-specific layout rules unless it deliberately opts in. |

An adapter wraps an external API or process, such as an HTTP service or a CLI subprocess using stdio. Native renderers and codecs are framework implementation, not adapters. In `narthex-tools`, the composition root registers the package-root `renderers.py` and `codecs.py`; import-linter keeps those presentation modules higher in the layer order than commands and providers.

For assets, the proposed boundary is:

- The library may expose a neutral `AssetRegistry` or `AssetProvider` through `ctx.assets`; it must not scan `assets/*` or import project tooling.
- `NarthexProject` in `narthex-tools` declares the assets root and builds the registry from project files.
- The tools template service consumes that registry by key. It does not become a global runtime service.
- If runtime API changes are undesirable, the user application can expose `ctx.assets` on its own context subclass instead.

For templates, the library supplies generic rendering primitives. The tools package owns project and scaffold template services; the user application owns its output templates.

## Two layouts, kept separate

Do not use one tree for both the tools distribution and an application built with it.

### `narthex-tools` itself

Native renderers and codecs belong beside the composition root, not under `adapters/`. Apply the same model to the tools distribution. A proposed target is:

```text
src/narthex_tools/
├── app.py
├── settings.py          # optional
├── commands.py          # or commands/ when it grows
├── services.py          # or services/ when it grows
├── contracts/           # ports and DTOs
├── adapters/            # only when needed
├── domain/              # project and domain models, if needed
├── renderers.py
├── codecs.py
├── assets/              # optional tool-owned resources
└── __main__.py
```

This is a proposal, not the current layout. `command_groups/`, `clientgen/`, `templates/`, and `project/` are not required. Generator implementations and template resources remain behind services, adapters, or assets; no separate public directories are mandated. The `NarthexProject` model may use the domain layer when project rules justify it, but its internal module organization is not a public application convention.

The current entry point is `narthex_tools.cli:main`. Changing to the proposed root layout would require an entry-point and packaging migration; this note does not perform that migration.

### Application built with `narthex`

A small application can use package-root modules:

```text
src/<app_name>/
├── app.py
├── settings.py          # optional
├── commands.py          # or commands/ when it grows
├── services.py          # or services/ when needed
├── assets/              # optional project assets
├── contracts/           # only when ports are needed
├── adapters/            # only when needed
├── domain/              # only when domain rules exist
├── renderers.py         # only when needed
├── codecs.py            # only when needed
└── converters.py        # optional token conversions, imported by app.py
```

`converters.py` is optional. When an application declares conversions with
`@converter`, `app.py` imports that module explicitly for its registration side
effects; the runtime does not discover modules by filename.

A larger application may use an optional `cli/` package instead of flattening those modules. Tool-specific generator and command-group directories are not application conventions. Templates, if needed, are user-owned assets whose keys and locations are declared by the project model; no top-level `templates/` directory is mandated.

## Current observations

- The Python `narthex-tools` package currently separates `cli/app.py`, the `cli/commands.py` registry, `cli/command_groups/`, `cli/services/`, `cli/contracts/`, and CLI-owned templates.
- The scaffold generates `__init__.py`, `__main__.py`, and an initial `cli.py`. The `narthex add` command can write a command module but deliberately leaves registration to the project.
- `doctor` currently reports interpreter and optional-package health. `check` loads an application and lints its declarations; it does not provide a general source-layout whitelist.

## Conventions discussed

- A `cli/` directory is optional. Small applications can flatten `app.py`, `settings.py`, `commands.py`, and `services.py` into the package root; larger applications can keep commands in a separate `cli/` package.
- Command modules can be explicit and registered through one composition point. Filesystem names do not themselves determine command paths; `CommandGroup` and `include`/`flatten` determine the runtime tree.
- Services implement use cases, contracts define ports and data shapes, and domain code contains business entities and rules. Adapters wrap external APIs or processes; native renderers and codecs are framework implementation, not adapters. Templates are resources consumed by services or rendering code, not a separate architectural layer by themselves.
- App settings can live in `settings.py` or a `settings/` package and are wired through `App(settings=Settings(Config))`. They are part of the app declaration and should be checked, not ignored.
- `__main__.py` and public `__init__.py` files can be thin generated shims. Internal package initializers may be docstring-only, while public re-exports and registration imports remain explicit.
- A target-aware doctor could report the settings model and config-file presence. An absent optional config file is not necessarily a failure; invalid settings and required layout violations belong in `check`.

## Open decisions and follow-up

- The tools-internal module organization for `NarthexProject` is an implementation detail; it must not become a required application directory or public layout.
- Whether the model is code, a manifest, or both, and how much of the source layout should be enforced versus merely reported.
- Whether command registration remains explicit, whether `narthex add` updates a registry, and whether any discovery mechanism is introduced.
- How generated files are marked and how user edits are preserved.
- How `check` and `doctor` divide project validation from environment diagnostics.

Follow-up tasks reference this note and should resolve these decisions before implementation.

## Follow-up tasks

- TASK-75: Define the static NarthexProject model and ownership.
- TASK-76: Define source-layout projection and generated entry points.
- TASK-77: Add project and settings diagnostics to check and doctor.
