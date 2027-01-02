---
name: demo
description: A demo app.
---

# demo

A demo app.

## Commands

### `demo greet`

Say hello.

A longer description.

- `name`, str, required
- `times`, int, optional, default `1`: How often

### `demo bare`

### `demo deploy`

Deploy it.

- `target`, Literal['dev', 'prod'], required, choices: `dev`, `prod`: Where to deploy
- `token`, str, optional, default ``, secret: The token

### `demo count`

Count things.

- `n`, int, required
- `tags`, list[str], optional: Tags to attach

### `demo report forced`

Force the report.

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

## Settings

- `token`, str, secret: API token
- `region`, str: Where the work runs
- `verbose`, bool
