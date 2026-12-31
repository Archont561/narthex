# invoice-rs — the same example, written in Rust

`examples/invoice-py` is the reference: a small ledger of invoices with nine
commands, a text view, a template, hooks, a secret and a dry run. This is the
same ledger declared with the Rust attribute macros — commands, dependencies,
providers, hooks, renderers, the failure kinds, the same JSON file on disk —
so the two directories can be read side by side.

The two are meant to answer alike, and `crossgrain run invoices-parity` is what
says so: it runs one script through both apps and compares the exit code, both
streams and the ledger file, byte for byte. A difference that cannot be closed
yet has to be declared in `conformance/invoices/known-differences.json` with its
reason, and the harness fails both ways — when a declared difference stops
differing, and when an entry outlives the step it names. The file is empty:
nothing the two say differs any more.

## Run it

```console
$ cd examples/invoice-rs
$ cargo run --quiet -p invoice-rs -- new "Ada Lovelace" 1200
#1    Ada Lovelace            1200.00  open — outstanding
# the same command the Python README starts with, and the same line back: the
# renderer this app registers draws it on both sides, and the ledger it writes
# is the same file, byte for byte

$ cargo run --quiet -p invoice-rs -- --json new "Ada Lovelace" 1200
{"id":1,"customer":"Ada Lovelace","amount":1200.0,"state":"open"}
```

Every command in the Python README takes the same argv here: `new`, `send`,
`pay`, `list`, `show`, `total`, `report`, `summary` and `whoami`.
`conformance/invoices/script.json` is where those lines live, and the
differential run below compares them step by step.

`--json` is how a program reads a record; on a pipe the framework writes
tab-separated rows, and `--table` asks for the table a terminal would get. The
ledger is `invoices.json` in the working directory, or whatever `INVOICE_FILE`
names — the same rule as the Python app, and the same file on disk.

## What the two declare alike

The renderers are one: this app registers `invoice_text` for `Invoice` and
`summary_text` for `SummaryRow`, the pipeline asks for them before it draws
anything itself, and `list`/`summary` render item by item because the commands
return `list[Invoice]` and `list[SummaryRow]`. So `new`, `list`, `show`, `send`
and `pay` print `#1    Ada Lovelace            1200.00  open — outstanding`
here exactly as there, and `summary` prints
`Ada Lovelace          1200.00  (1 invoice)`.

The plan is one too (TASK-72's third criterion): `new`, `send` and `pay` take
it with `#[command(plan)]`, so `--dry-run` records the step and writes nothing, and
the before hook reads `plan.dry_run()` — Python's `ctx.dry` — to say so.

```console
$ cargo run --quiet -p invoice-rs -- --dry-run new "Ada Lovelace" 1200
(dry run: nothing will be written)     # stderr
would add an invoice for Ada Lovelace (1200.00), open
```

The script runs `--dry-run` in a scenario of its own now, and the ledger it
leaves behind is compared like any other.

Everything else is compared and matches byte for byte: the exit codes, the
records under `--json`, the framework's own layouts — the box table a terminal
or `--table` asks for, the TSV rows a pipe gets — the error trees with their
hints (`NotFound` is 4, `Conflict` is 5), the secret that never reaches the
output, and the ledger file.

The framework's own drawing is the engine's, not the app's, so an app-declared
renderer cannot cover it: the box table and the error tree are what
`crates/narthex-core/src/render/rich.rs` draws, the port of the reference's
`output/rich.py` (TASK-74). An app picks that layout with
`#[app(output = "rich")]`; the plain one is the default, and the
pipeline's own fixtures are recorded on it.

## The differential run

```console
$ crossgrain run invoices-parity
invoices-parity: 46 case(s) identical
```

It builds this crate, runs every step of `conformance/invoices/script.json`
through both apps in directories of their own, and compares four channels: the
exit code, stdout, stderr and the ledger. The report lands in
`target/invoices/report.json`, deterministic to the byte.

## Its tests

```console
$ cargo test -p invoice-rs
```

Twelve tests, and the same claims as `invoice-py`'s: a new invoice is open and
numbered from one, the ledger stays written, `report` is TSV on a pipe, a move
backwards is refused with exit 5, a missing invoice is exit 4 with its hint, the
token never reaches the output, a missing token is a usage error, and a dry run
declares its write and makes none.
