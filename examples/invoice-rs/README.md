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
$ cargo run --quiet -p invoice-rs -- --json new "Ada Lovelace" 1200
{"id":1,"customer":"Ada Lovelace","amount":1200.0,"state":"open"}

$ cargo run --quiet -p invoice-rs -- report
customer        count   amount
Ada Lovelace    1       1200.0
```

`--json` is how a program reads a record; on a pipe the framework writes
tab-separated rows, and `--table` asks for the table a terminal would get. The
ledger is `invoices.json` in the working directory, or whatever `INVOICE_FILE`
names — the same rule as the Python app, and the same file on disk.

## What the Python app says that this one cannot, yet

| The Python app | Here | Why |
|---|---|---|
| `@app.renderer(Invoice)` | the framework's table | `pipeline::emit` never consults `document.renderers`, and the builder cannot register one |
| `@app.renderer(SummaryRow)` over `summary.txt.j2` | the same table `report` prints | no renderer to register the template through |
| `plan: Plan`, `plan.step` | the write happens | there is no plan, and `Cx::dry_run` never reaches a body |
| `ctx.dry` in a before hook | no before hook | same missing context |

So `new`, `list`, `show`, `send` and `pay` print a table where Python prints
`#1    Ada Lovelace            1200.00  open — outstanding`, and the script runs
no `--dry-run` at all: a dry run here would write the ledger, which is worse
than not offering one. TASK-72 closes all four.

Everything else is compared and matches byte for byte: the exit codes, the
records under `--json`, the framework's own table and TSV layouts, the error
trees with their hints (`NotFound` is 4, `Conflict` is 5), the secret that never
reaches the output, and the ledger file.

## The differential run

```console
$ crossgrain run invoices-parity
invoices-parity: 39 case(s) identical (9 recorded difference(s) still needed)
```

It builds this crate, runs every step of `conformance/invoices/script.json`
through both apps in directories of their own, and compares four channels: the
exit code, stdout, stderr and the ledger. The report lands in
`target/invoices/report.json`, deterministic to the byte.

## Its tests

```console
$ cargo test -p invoice-rs
```

Seven tests, and the same claims as `invoice-py`'s: a new invoice is open and
numbered from one, the ledger stays written, `report` is TSV on a pipe, a move
backwards is refused with exit 5, a missing invoice is exit 4 with its hint, the
token never reaches the output, and a missing token is a usage error.
