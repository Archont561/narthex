# narthex-core

The portable engine behind `narthex`: what a run needs when the authoring
surface is somebody else's.

- **The IR** (`ir`): the document a builder or a macro expansion produces, its
  strict reader and its writer, with the key order and the formatting the Python
  writer uses.
- **The argv grammar** (`argv`): tokenizing, binding, suggestions and the walk
  over the command tree.
- **The pipeline** (`pipeline`): policy, dependency injection, middleware and
  the executor seam, ending in the `Report` a run answers with.
- **The Host SPI** (`host`): the three crossings a run makes — `call` for a
  handler or a hook, `provide` for a provider, `ask` for a prompt — and nothing
  else reaches out of the crate. `narthex-py` implements that trait over Python
  callables, which is how one engine runs two authoring languages.
- **Rendering** (`render`): a value as the bytes an app asked for, plus the
  canonical formatters — a table, tab-separated rows, JSON.

Most authors want `narthex`, which re-exports this crate with the facade in
front of it.

Licensed under MIT.
