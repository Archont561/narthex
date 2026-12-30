# invoice — the worked example

A small ledger of invoices: eight commands, one data shape, a text view and a
template, hooks, a secret, and six tests. It exists to be read — every feature it
uses is one a real CLI needs, and none is used twice for the sake of the
demonstration.

## Run it

```console
$ cd examples/invoice-py
$ pip install -e .
$ invoice new "Ada Lovelace" 1200
#1    Ada Lovelace            1200.00  open — outstanding

$ invoice new "Grace Hopper" 300.5 --as-draft
#2    Grace Hopper             300.50  draft — outstanding

$ invoice send 2
#2    Grace Hopper             300.50  open — outstanding

$ invoice pay 1
#1    Ada Lovelace            1200.00  paid
```

Without installing it, `python -m invoice` from this directory does the same.

## The pipeline is a first-class caller

```console
$ invoice report
customer            count   amount
Ada Lovelace        1       1200.0
Grace Hopper        1       300.5

$ invoice report | cut -f3
amount
1200.0
300.5

$ invoice report | tail -n +2 | cut -f1
Ada Lovelace
Grace Hopper
```

A terminal gets a table and a pipe gets tab-separated values, because `cut` cannot
read a box. `invoice list` looks the same either way: it is rendered by the app's
own function, and an app's own renderer is never overruled. `report` has no
renderer, so it is the one that switches.

For a program that wants more than one column, `--json` is the better answer:

```console
$ invoice --json list | jq '.[] | select(.state == "open") | .customer'
"Ada Lovelace"
```

## The secret

```console
$ invoice whoami --token CANARY-please-do-not-print
user	demo
token_length	24

$ INVOICE_TOKEN=abc123 invoice whoami
user	demo
token_length	6

$ invoice whoami
invoice:
└── error: missing --token
```

The token is a `Secret[str]`: it prints as `********`, it never reaches a record,
and it never appears in an error. It is *accepted* on the command line, because
refusing would only push people to the next worst thing — but `narthex check`
reports it, and says to give it an `env=`:

```console
$ narthex check --target invoice.app:app
invoice: ok, 14 command(s), 15 input(s)
```

The app passes because `whoami`'s token names `env="INVOICE_TOKEN"`.

## A dry run

```console
$ invoice --dry-run new "Ada Lovelace" 1200
(dry run: nothing will be written)
would add an invoice for Ada Lovelace (1200.00), open
$ ls invoices.json
ls: invoices.json: No such file or directory
```

The step text names only what the caller passed in, never something the step
itself would have made: in a dry run the body does not run, so there is no
invoice to take an id from.

## The same app in Rust

`examples/invoice-rs` declares this ledger with the Rust authoring API. It is
the other half of the differential run — `crossgrain run invoices-parity` runs
both apps over `conformance/invoices/script.json` and compares the exit code,
both streams and the ledger file — and what the Rust facade cannot express yet
(a registered renderer, a template, a plan) is listed, with its reason, in
`conformance/invoices/known-differences.json`.

## Read it in this order

| File | What it shows |
|---|---|
| `invoice/services/store.py` | A data shape, the states it moves through, and errors that are *data*: `NotFound` is exit 4, `Conflict` is 5 |
| `invoice/app.py` | The app: `@app.cmd`, `Depends`, `plan: Plan`, a custom-text renderer and a template-calling renderer, a before hook and an after hook, a `Secret` |
| `invoice/templates/summary.txt.j2` | A template of the app's own, found because `App(templates=...)` names the directory |
| `tests/test_invoice.py` | What a reader would write first: twelve assertions, no knowledge of the framework's insides |

## The four things worth noticing

**The split is enforced.** `customer: str = Argument()` is a positional and
`*` makes the rest options. Write `Option` on the positional, or `Argument` on a
keyword, and the app refuses to build and names the other one.

**A record is one line when piped.** That is the framework, not this app, and it is
why `report | cut -f3` works with no work from the app at all.

**An app's renderer wins.** `list` is drawn by `invoice_text`, which is exactly as
wide as it looks, on any stream. The framework lays out what the app did not.

**A write is a plan step.** `new`, `send` and `pay` take `plan: Plan` and put
the write inside `with plan:`, so `--dry-run` runs the reporting and skips the
writing.

## Its tests

```console
$ pytest
14 passed
```
