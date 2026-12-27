# invoice-rs — the same example, written in Rust

`examples/invoice-py` is the reference: a small ledger of invoices with nine
commands, a text view, a template, hooks, a secret and a dry run. This is the
same ledger declared with the Rust authoring API — the builder, providers,
hooks, the failure kinds, the same JSON file on disk — so the two directories
can be read side by side.

The point is not that the two are identical. It is that where they are not, the
difference has a name and a task: `conformance/invoices/known-differences.json`
lists each one, and `crossgrain run invoices-parity` fails when a listed
difference stops existing.

## Run it

```console
$ cd examples/invoice-rs
$ cargo run --quiet -p invoice-rs -- new "Ada Lovelace" 1200
# the same command the Python README starts with; what the framework prints
# here is its own table for the invoice's four fields, one of the differences
# listed below, and the ledger it writes is the same file, byte for byte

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
it with `handler_plan`, so `--dry-run` records the step and writes nothing, and
the before hook reads `plan.dry_run()` — Python's `ctx.dry` — to say so.

```console
$ cargo run --quiet -p invoice-rs -- --dry-run new "Ada Lovelace" 1200
(dry run: nothing will be written)     # stderr
would add an invoice for Ada Lovelace (1200.00), open
```

The script runs `--dry-run` in a scenario of its own now, and the ledger it
leaves behind is compared like any other.

Everything else is compared and matches byte for byte: the exit codes, the
records under `--json`, the framework's own table and TSV layouts, the error
trees with their hints (`NotFound` is 4, `Conflict` is 5), the secret that never
reaches the output, and the ledger file.

## The differential run

```console
$ crossgrain run invoices-parity
invoices-parity: 46 case(s) identical (7 recorded difference(s) still needed)
```

It builds this crate, runs every step of `conformance/invoices/script.json`
through both apps in directories of their own, and compares four channels: the
exit code, stdout, stderr and the ledger. The report lands in
`target/invoices/report.json`, deterministic to the byte.

## Its tests

```console
$ cargo test -p invoice-rs
```

Ten tests, and the same claims as `invoice-py`'s: a new invoice is open and
numbered from one, the ledger stays written, `report` is TSV on a pipe, a move
backwards is refused with exit 5, a missing invoice is exit 4 with its hint, the
token never reaches the output, a missing token is a usage error, and a dry run
declares its write and makes none.
