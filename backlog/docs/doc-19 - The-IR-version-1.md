---
id: doc-19
title: The IR, version 1
type: specification
created_date: '2026-12-03T00:00:00Z'
updated_date: '2026-12-03T00:00:00Z'
---

# The IR, version 1

> Rebased from *The IR, version 4*: the current function-only renderer format is
> defined as v1. Versions 2–4 from the former numbering are obsolete and are not
> accepted or migrated. The stable ID remains `doc-19` because other documents and
> tasks refer to it; the ID does not change when the subject does.
>
> Written after the fact, from the code. Python writes the IR
> (`narthex/core/serialize.py`, `IR_VERSION = 1`); the native reader validates it
> for execution, while Python walkers and linter projections consume it at their
> own boundaries. This is the prose that says what it is, so that a second
> implementation has a contract and not a blog post. Every JSON below was produced
> by this package.

The IR is the contract between the Python authoring surface and any other engine.
Everything an app *declares* — its groups, commands, inputs, dependencies, renderers,
hooks and settings — is expressed as plain JSON, and every tool the framework has
(`check`, `lint`, the MCP tool list, `--json` help) is a reading of that JSON rather
than of the Python objects.

## 1. The document

```json
{
  "ir": 1,
  "kind": "app",
  "name": "demo",
  "help": "Demo.",
  "mcp": null,
  "hooks": [],
  "renderers": [],
  "command": null,
  "commands": [ ... ],
  "apps": [ ... ],
  "problems": [],
  "settings": null
}
```

| Key | Type | Meaning |
|---|---|---|
| `ir` | integer | **The required version marker.** A missing marker is an error (§7). |
| `kind` | `"app"` \| `"group"` | What the node is. An app is a group that is a root. |
| `name` | string | The word the node is invoked by. |
| `help` | string | The one-line help; `""` when none was given. |
| `mcp` | `true` \| `false` \| `null` | Whether the node is exposed to an agent; `null` is "not decided here". |
| `hooks` | array | The lifecycle hooks declared on the node (§5). |
| `renderers` | array | The renderers declared on the node (§5). |
| `command` | object \| `null` | The descriptor of the node's own command — a group with a `""` command runs it when named without a word. An app's root has none. |
| `commands` | array | One entry per command declared directly in this node, each a *mount wrapper* (§2). |
| `apps` | array | One entry per sub-app mounted here: itself a full node (§1), with the same keys minus `apps`/`settings` at depth. |
| `problems` | array | Declaration problems. Non-empty means the node does not build (§6). |
| `settings` | object \| `null` | The settings model of the root; only at the root. |
| `$defs` | object | The shape of every model a return names, keyed by import path (§5.1). Absent when no return names a model. |

Two properties are load-bearing:

- **A node nests.** `apps` holds nodes of exactly this shape, so the document is a tree
  of the same object at every depth, and a reader needs one parser, not two. (The one
  asymmetry: `settings` appears only at the root, because a settings model is per app.)
- **A node describes itself and its children, never its parent.** The path of a command
  is the words a reader walked to reach it, not a field.

## 2. A mount wrapper, and a command descriptor

An entry of `commands` is a **wrapper**, because a command can be mounted under a name
that is not its function name:

```json
{ "kind": "command", "name": "calc", "command": { ...descriptor... } }
```

`name` is the mounted word; `command.name` is the function's own name. When the two
differ, the mounted one is what a user types and the inner one is what a traceback
says. A sub-app in `apps` has the same wrapper keys (`kind`, `name`) *plus* the full
node shape, and `command` holds the sub-app's own `""` command when it has one.

The descriptor:

```json
{
  "kind": "command",
  "name": "greet",
  "summary": "Greet someone.",
  "description": "",
  "returns": { "kind": "return", "type": "str", "qualnames": [] },
  "mcp": null,
  "builtin": false,
  "context": false,
  "params": [ ...inputs... ],
  "depends": [ ...dependencies... ],
  "module": "demo.cli",
  "qualname": "greet",
  "file": "demo/cli.py",
  "line": 14,
  "problems": []
}
```

- `summary` is the first line of the docstring; `description` is the rest. Both are
  `""` when there is no docstring — never `null`, so a consumer never tests for both.
- `returns` is a **type node** (§3.1); `type: null` is a command that returns nothing.
  It also carries `qualnames`: the import paths of the classes the annotation names,
  and `[]` when it names none (§5.1).
- `builtin` marks a command the framework itself mounts (`shell`, `check`, `completion`).
  A lint rule can skip them; nothing else should treat them differently.
- `context` is true when the handler asks for the application context.
- `module`, `qualname`, `file`, `line` locate the handler. `file` is relative to the
  `base` the document was written with; with no `base` it is absolute.
- `problems` are this command's declaration problems, so one bad command can be
  described without failing the document.

There is **no `command.id` and no `param.id`**, and that is a decision rather than an
omission: identity in this IR is the *path* — the words from the root to the node, plus
`name` at each level. A path is what a user types, what help prints, and what a second
implementation can reproduce without agreeing on a UUID scheme. A stable machine id is
worth adding when something needs to survive a rename; nothing does yet, and guessing
now would freeze a guess.

## 3. An input

```json
{
  "kind": "input",
  "name": "times",
  "type": "int",
  "positional": false,
  "flag": "--times",
  "required": false,
  "default": 2,
  "choices": null,
  "help": "How many",
  "prompt": null,
  "secret": false,
  "env": null,
  "declared": "Option"
}
```

| Key | Meaning |
|---|---|
| `name` | The parameter name — what a handler receives. |
| `type` | The annotation as text (§3.1). |
| `positional` | Typed by position, not after a flag. |
| `flag` | `--times`, or `null` for a positional. `_` in the parameter name is `-` in the flag. |
| `required` | No default, or a bare `Argument()`. |
| `default` | The default **as a JSON value of the type**, not as Python — see below. |
| `choices` | The members of a `Literal`/`Enum`, or `null`. |
| `help` | The one-line help, or `null`. |
| `prompt` | The question asked when the value is missing, or `null`. |
| `secret` | Masked when echoed, never recorded, never completed. |
| `env` | The environment variable the value may come from, or `null`. |
| `declared` | Which declarator was written: `"Option"`, `"Argument"`, `"Field"`, or `"plain"`. |

Three rules that a second implementation can get wrong:

1. **`default` is typed, not stringly.** `default: 2` for an `int`, `default: false` for
   a `bool`, `[]` for a `list[str]` — never `"2"`. A default that JSON cannot hold is
   written as its `repr` (a `Path`, a `Decimal` that is not finite), and a consumer that
   needs the value asks the type's conversion.
2. **`required` and `default` are independent.** A required input has `default: null`,
   but `default: null` does *not* imply required: `str | None = Option(None)` is
   optional with an explicit `null`.
3. **`declared` is not a hint, it is the declaration.** The split rule (`Option` for
   flags, `Argument` for positionals, `Field` in a settings model) means a misplaced
   declarator never reaches the IR — it is a startup problem. `"plain"` is the value for
   an input declared with no declarator at all.

An input that came from the environment is **not** distinguished in the descriptor: the
IR is what the app declares, and `env` says where a value *may* come from. *Where a
particular value did come from* is runtime provenance — `origin`, `source` —
which is not part of the IR. (Task 44's records carry `source: default | env | argv`;
the descriptor carries the contract, not the run.)

### 3.1 The type of an input

`type` is the annotation rendered as text, because the IR has to be readable by a
Rust program that has no Python type objects. Rendering follows `text_of(annotation)`:

| Annotation | `type` |
|---|---|
| `int` | `"int"` |
| `str` | `"str"` |
| `bool` | `"bool"` |
| `float` | `"float"` |
| `Decimal` | `"Decimal"` |
| `Path`, `PurePath` | `"Path"`, `"PurePath"` |
| `str \| None` | `"str \| None"` |
| `list[str]`, `Sequence[int]` | `"list[str]"`, `"Sequence[int]"` |
| `Literal["a", "b"]` | `"Literal['a', 'b']"` |
| an enum | its class name |
| a dataclass, a model | its class name |

**The twelve v0 types and their constraints** are the conversions registered in
`narthex/core/conversion/builtins.py`, each of which declares the JSON Schema type a
value arrives as:

| Type | JSON kind | Constraint of the token |
|---|---|---|
| `bool` | `boolean` | `true/false/yes/no/1/0/on/off`, case-insensitive |
| `int` | `integer` | `int(token)`; no float, no empty |
| `float` | `number` | `float(token)`; accepts `inf`, `nan` as Python does |
| `Decimal` | `number` | `Decimal(token)`; exact, never binary |
| `str` | `string` | the token unchanged |
| `Path`/`PurePath` | `string` | `Path(token)`; never resolved, never expanded |
| `Literal`/`Enum` | `enum` | one of the members, matched by value; the error lists them |
| a sequence | `array` | one conversion per occurrence |
| a mapping | `object` | not accepted from a token |
| a dataclass | `object` | not yet accepted from a token (v0) |
| `None` | `null` | not accepted from a token |
| anything else | `{}` | accepted only with a registered `@converter` |

A type that no conversion is registered for is `{}` — *open*, not an error: an input
whose type comes from a `@converter(...)` declared in another module is legal, and the
IR says it is not one of the twelve.

## 4. Dependencies, renderers, hooks, settings

```json
{ "kind": "dependency", "name": "get_shell", "module": "narthex.shell.service",
  "qualname": "get_shell", "file": "...", "line": 12, "cache": true, "context": true }
```

A dependency is named and located; `cache` is whether its value is reused within one
invocation; `context` is whether it asks for the app context.

```json
{
  "kind": "renderer",
  "name": "Invoice",
  "module": "shop.cli",
  "qualname": "render_invoice",
  "file": "shop/cli.py",
  "line": 14,
  "returns": { "kind": "return", "type": "str", "qualnames": [] }
}
```

A v1 renderer is a function. `name` is the rendered shape's text (`type_name(shape)`);
`module`, `qualname`, `file` and `line` locate the function, and `returns` describes
its return annotation. A renderer function may build custom text or call
`ctx.render_template(...)`; the template name is runtime behavior and is not in the IR.

`hooks` is an array of `{ "kind": "hook", "name": "before", "module": ..., "qualname": ..., "file": ..., "line": ... }`,
in **declaration order** — order is the contract for hooks, so a consumer must not sort.

`settings` is either `null` or `{ "kind": "settings", "type": "<ClassName>", "params": [ ...inputs... ] }`,
where each param is an input (§3) with `flag: null` and `positional: false`: a setting
is set by `--set NAME=VALUE` or the environment, never by a flag of its own.

## 5. The v1 baseline

Version 1 is the complete format described in this note. Inputs carry `env` and
`declared` where applicable; returns carry `qualnames`; the root may carry `$defs`;
and renderers are functions. These are all parts of the same baseline, not later
schema additions or upgrade steps. `secret` being valid only on a non-positional or
prompted input is a lint rule, not a schema constraint.

Under the former numbering, versions 2, 3 and 4 are obsolete. A reader of this format
refuses them; it does not migrate their documents into v1.

### 5.1 Return model names and `$defs`

| Field | Where |
|---|---|
| `qualnames` on a return | §2 — the import paths the annotation names, `[]` for primitives |
| `$defs` at the root | §1 — one JSON Schema definition per model named by any return, keyed by import path |

A return says `"type": "Invoice"` so that help can print it, and `"qualnames":
["shop.models.Invoice"]` so that a process which has never imported the app can. Both
are needed, and neither follows from the other: `type` is a rendering and cannot be
parsed back reliably, `qualnames` is what an importer can resolve.

`$defs` is JSON Schema's own vocabulary, so a consumer that already follows `$ref`
(OpenAPI 3.1 is JSON Schema) learns nothing new:

```json
"$defs": {
  "shop.models.Invoice": {
    "type": "object",
    "properties": { "number": { "type": "integer" }, "customer": { "type": "string" } },
    "required": ["number", "customer"],
    "x-narthex-model": "dataclass"
  }
}
```

`x-narthex-model` is the one non-standard key, and it exists because a generator has to
know what to import: `dataclass`, `typeddict`, `namedtuple`, `pydantic`, `enum` or
`plain`. The first five are decided by what the class *is*; `plain` is the fallback for a
class that is none of them, described from its own public annotated attributes -- which
is exactly what :mod:`narthex.output.shapes` writes when it renders one, so a schema and
the output agree. A class with no annotations of its own has nothing to describe and is
refused.

`narthex manifest --strict` (and `narthex ir --strict`) refuses `plain` instead. The
default is permissive because the runtime supports such an object; `strict` exists for a
consumer that would rather be told a type is unmodelled than be handed a shape inferred
from a convention. A refused return leaves its definitions out of `$defs` and adds a
`problem` at its command path; the rest of the document is written either way, so one
return the consumer cannot model does not hide the nineteen that worked.

A model this version cannot describe -- one that refers to itself, or a class that is
not a model -- leaves its definitions out and appends the reason to `problems`. A
generator reads that as "not known", which is honest, instead of reading an absent key
that could mean "nothing to say".

### 5.2 Function renderers

In v1, renderers are registered functions, not template declarations. Their descriptor
identifies the rendered shape and the function that handles it. There is no `template`
key or `legacy` wrapper. A function may call `ctx.render_template(...)` with a name
chosen at runtime, or return custom text; a template name is therefore not a property of
the renderer declaration.

## 6. Reading a document: strict validation and lightweight walkers

The native reader (`narthex-core::ir::read_document`) and the explicitly strict
Python validator (`narthex.core.ir_schema.validate_document`, also available as
`narthex.core.serialize.validate_document`) implement the same refusal contract.
Python's `narthex.core.serialize.walk` and `narthex_tools.services.ir.walk` are
instead lightweight traversal helpers: they require a valid root `ir` marker but
do not reject unknown keys or validate required child shapes. `walk_unchecked`
performs neither version nor schema validation. The linter's `SerializedCommand`
projections read only the fields their rules use; they are not strict document
validators. Consumers that need strict validation must use one of the two strict
readers before projecting commands. The refusal fixtures derive their expected
messages from the Python validator, and the Rust stage test checks byte equality.

A strict reader must refuse:

- **An unknown key is an error**, not ignored. A document with `"param": []` where
  `"params"` was meant is a typo that must not pass as an empty command. `$defs` is
  legal only at the root (§1); there is no opaque `legacy` renderer payload.
- **A missing required key is an error**, except the ones this document marks nullable.
- **A version other than 1 is refused**; it is never guessed at or migrated.
- **A document that does not build** has `problems` and no tree: `commands` and `apps`
  are absent or empty, and reading a path under it is an error, not an empty answer.

Every error names the **JSON path** of the place it was found — `commands[3].command.params[1].type` —
because "invalid document" is not a message a person can act on.

## 7. Versioning

`ir` is the only version marker. This specification defines the current format as
version 1; `IR_VERSION` is `1` and `IR_VERSIONS` is `(1,)`. This is a rebase of the
function-only renderer format, not a migration path from the former numbering. Former
versions 2, 3 and 4 are obsolete and refused; no older numbered format is upgraded.
The reader checks the version marker, then consumes v1 as-is; there is no migration or
normalization step.

- **No `ir` key is an error.** A document without the required marker is not treated as v1.
- **Only version 1 is supported.** A reader refuses versions 2–4 and any other value.
- **A version bump is required when a key is added, removed or changes meaning.** Not
  for a new command, a new name, or a new value of `type`.
- **The reader does not fill in fields or normalize old shapes.** A document must
  already follow the v1 contract; an ambiguous or obsolete format is an error.

## 8. What the IR is referenced by

- **`--json --help`** answers `{ "help": { "app", "node", "asked", "usage", "commands", "apps" } }` —
  a reading of the node, not of the whole document, so it never needs a template and
  never needs Jinja2 (which is why it is the one form that works on a bare install).
- **`narthex check`** reads the document and reports its `problems`.
- **The linter** (`narthex_tools/services/linter.py`) reads
  `SerializedCommand(descriptor)` — a projection of the same shape, so a rule
  sees the fields it needs. It is not a strict document validator; strict
  validation remains at the native reader boundary described in §6.
- **The MCP tool list** is a projection of the document: each command with `mcp` true
  (or not false, under an app with `mcp: true`) becomes one tool whose input schema is
  `schema(annotation)` for each input, and whose description is `summary`.
- **`narthex clients`** reads the document and nothing else, and writes a typed client
  in Python, TypeScript or Rust. It is the case the `$ref`/`$defs` pair exists for: a
  command's `returns.qualnames` is an import path, `$defs` is keyed by that path, and
  the client's method carries the model's name and fields rather than `unknown`. The
  generator never imports the app, so a manifest checked into a repository years ago
  still generates a client -- and the client it writes has no runtime dependency on
  narthex, because it speaks the command line like any other caller.
  When `$defs` is absent, it still generates; its results are `Any`/`unknown`/`String`,
  which is a reader saying what the document describes.

## 9. Invariants a second implementation must reproduce

1. **Same tree at every depth** — a sub-app is a node, not a special case.
2. **Mount name is not function name** — `name` in the wrapper, `command.name` inside.
3. **Defaults are typed JSON**, never tokens.
4. **`required` and `default: null` are independent.**
5. **A strict reader refuses an unknown key**, with its JSON path; lightweight
   Python walkers do not claim that validation.
6. **A non-v1 version is refused**, never guessed at.
7. **Identity is the path**, until something needs an id that survives a rename.
8. **The IR describes declarations, not runs** — provenance, origins and values are not
   in it.
