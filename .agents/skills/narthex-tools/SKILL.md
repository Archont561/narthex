---
name: narthex-tools
description: "Build command-line tools: check one, start one, run one."
---

# narthex

Build command-line tools: check one, start one, run one.

## Commands

### `narthex add`

Add a command module to a project: the file, with the function its decorator will name.

The file holds the function and nothing else. Registering it on the app is a
change to a module this command did not write, so it is left to you -- the
module is written where the registration will find it.

- `path`, str, required: The command to add, as the words that type it: users/search
- `package`, str | None, optional: The import package; the one directory under src/ by default
- `force`, bool, optional, default `False`: Overwrite the module if it is already there

### `narthex check`

Check an app and its project: declarations, documentation, settings and required layout. Exits 1 when something is wrong.

Nothing is run: the app is imported and resolved the way the engine
resolves it, and the linter reads what it declares. Project layout and
settings declarations are checked as well. A problem is listed with the
command path, and the line, it was found at.

- `target`, str, optional, default `.`: The app: module:attribute, a module with one App, or a project directory
- `path`, str, optional, default `.`: The directory to import it from

### `narthex clients`

Write a typed client for an app: one file, no runtime dependency on narthex.

The client builds a command line and decodes the app's ``--json`` output,
because the command line is the interface. Its methods carry the types of
their inputs and of what the command returns, taken from the manifest's
``$defs`` -- so ``show`` is ``Promise<Invoice>``, not ``Promise<unknown>``.

A file that is already there is left alone unless ``--force`` is given.

- `lang`, str, optional, default `python`: Target language: python, typescript or rust
- `out`, str, optional, default `.`: Directory to write the client into
- `target`, str, optional, default `.`: The app: module:attribute, a module with one App, or a project directory
- `path`, str, optional, default `.`: The directory to import it from
- `force`, bool, optional, default `False`: Replace a file that is already there

### `narthex commands`

List every command path of an app, one per line.

- `target`, str, optional, default `.`: The app: module:attribute, a module with one App, or a project directory
- `path`, str, optional, default `.`: The directory to import it from

### `narthex ir`

Print what the serializer writes for an app: every command, input, hook and renderer, as indented JSON.

- `target`, str, optional, default `.`: The app: module:attribute, a module with one App, or a project directory
- `path`, str, optional, default `.`: The directory to import it from
- `strict`, bool, optional, default `False`: Refuse a return type that is not a dataclass, TypedDict, NamedTuple, Enum or pydantic model

### `narthex docs`

Write the Markdown reference of an app: every command, its inputs and where it is defined.

The page is derived from the IR, never authored, so it cannot say something
the code does not. ``--out`` writes it to a file -- ``docs/commands.md`` in a
project is the usual place -- and stdout is the default so that a pipeline
can pick it up.

- `target`, str, optional, default `.`: The app: module:attribute, a module with one App, or a project directory
- `path`, str, optional, default `.`: The directory to import it from
- `out`, str | None, optional: Write the reference here instead of to stdout

### `narthex explain`

Say what a run would do: the command it reaches, the dependencies it builds, and the values it resolves.

The line is resolved by the same walk the engine uses, so ``explain`` fails on
a typo the way a run does, with the same sentence. Nothing is called: a
dependency listed here is one that *would* be built, not one that was.

- `line`, list[str], optional: The command line to explain, as separate words
- `target`, str, optional, default `.`: The app: module:attribute, a module with one App, or a project directory
- `path`, str, optional, default `.`: The directory to import it from

### `narthex new`

Write the files of a new CLI tool: an app that runs, and its first command.

NAME becomes the command, the package and the project directory. The
result runs as ``<name>`` or ``python -m <package>`` and needs nothing
beyond narthex.

- `name`, str, required
- `directory`, str | None, optional: Where to write the project; ./<name> by default
- `package`, str | None, optional: The import package; the name with dashes as underscores by default
- `force`, bool, optional, default `False`: Overwrite files that already exist

### `narthex doctor`

Say what the toolchain found: the interpreter, this tool, and the packages some commands need.

A missing optional package is not a failure of the tool: the library runs
without it. ``doctor`` says what is missing and which extra installs it, so
that the answer is in one place instead of in a traceback. With ``--target``
it also reports the app target, settings model, and local config-file presence;
those project diagnostics do not turn environment health into a project gate.

- `target`, str | None, optional: Also inspect an app: module:attribute, a module with one App, or a project directory
- `path`, str, optional, default `.`: The directory to import it from

### `narthex routes`

Print the resolved tree of an app: every command, the flags it takes, and where it is defined.

The CLI half of what doc-15 calls a route. A command line has one address,
which is its words, so there is no HTTP column until the HTTP surface
exists; ``has_http`` is in the record and is false for every command.

- `target`, str, optional, default `.`: The app: module:attribute, a module with one App, or a project directory
- `path`, str, optional, default `.`: The directory to import it from

### `narthex deps`

Print the dependency graph of an app: what each command asks for, and whether it is cached.

``--why NAME`` narrows it to the commands that ask for ``NAME``, which is the
question a scope bug actually poses: not "what does this command need" but
"who is building this".

- `target`, str, optional, default `.`: The app: module:attribute, a module with one App, or a project directory
- `path`, str, optional, default `.`: The directory to import it from
- `why`, str | None, optional: Show only the commands that ask for this dependency

### `narthex version`

The installed version of narthex.

## Global flags

- `-h, --help`: Show this help and exit.
- `--json`: Write records as NDJSON, one JSON document per line.
- `--table`: Lay records out as a table even when stdout is not a terminal.
- `--dry-run`: Run a command's plan steps without their bodies.
- `--no-input`: Never prompt; a missing input is an error.
- `-y, --yes`: Answer every confirmation with yes.
- `--set KEY=VALUE`: Override one setting; may be repeated.
- `--debug`: Print a traceback when a command fails.
- `--no-color`: Write no ANSI styles.
- `--version`: Print the version of the app and exit.
