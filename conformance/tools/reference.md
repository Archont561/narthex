# ledger

Keep a ledger.

2 command(s).

| Command | Summary |
| --- | --- |
| [`ledger add`](#ledger-add) | Add an entry. |
| [`ledger list`](#ledger-list) | List the entries. |

### `ledger add`

Add an entry.

```console
$ narthex add <amount> [options]
```

| Argument | Type | Default | Required | Help |
| --- | --- | --- | --- | --- |
| `amount` | `int` | — | yes | — |

| Option | Type | Default | Required | Help |
| --- | --- | --- | --- | --- |
| `--memo` | `str` | `` | no | What it was for |

Depends on `get_store`.

Defined at `src/ledger.rs:12`.

### `ledger list`

List the entries.

Every entry, oldest first.

```console
$ narthex list
```

No inputs.
