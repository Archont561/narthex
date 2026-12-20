---
id: doc-18
title: The argv grammar
type: specification
created_date: '2026-12-03T00:00:00Z'
updated_date: '2026-12-03T00:00:00Z'
---

# The argv grammar

> Written after the fact, from the code. The parser exists in
> `narthex/runtime/argv/` and is exercised by the suite; this is the prose that says
> what it accepts, so that the Rust port has something to be checked against that is
> not "whatever the Python does". Every example below was run against this package
> before it was written down.

Two parsers have to accept and reject exactly the same command lines. That is the
whole reason this document exists: the grammar is the most visible part of a CLI,
the least forgiving to change after release, and the part most easily got subtly
wrong twice.

## 1. The shape of a line

```text
line     := [ root-flag ]* word* [ "--" ] token*
word     := the name of an app mounted here, or a command in it
token    := an option, its value, or a positional value
```

The line is read in two passes, and the division of labour is the design:

1. **The walk** (`selection.py`) follows the *words* — the names of sub-apps and
   commands — and steps over the **root flags** wherever they stand. It stops at the
   first option that is neither a root flag nor one the command under the current node
   declares. This pass knows nothing about values, nothing about types, and nothing
   about `argparse`.
2. **The parse** (`parsing.py`) gives what is left to `argparse`, with the command's
   own inputs declared. Only this pass converts a token to a value, and only it reports
   an option the command does not have.

The consequence worth stating plainly: **root flags and a command's own options do not
have to be in any order.** These are the same command line:

```text
demo --json invoice list --state open
demo invoice list --state open --json
```

and so is `demo invoice --json list --state open`, because `invoice` is a sub-app the
walk steps *into*, and `--json` before `list` is still before the command is reached.

What the walk refuses, it refuses early and by name: a word that names nothing under
the node it stood under is an unknown command; an option that stood *before* the word
that would have named its command is an unknown option. Both are usage errors (exit 2),
never tracebacks.

## 2. Flag spelling

Each form below is accepted; the example is the exact text that was run.

| Form | Example | Means |
|---|---|---|
| long with a separate value | `--times 3` | `times = 3` |
| long with `=` | `--times=3` | `times = 3` |
| long switch | `--json` | the root switch is on |
| long switch negated | `--no-force-all` | `force_all = False` |
| long switch with a boolean value | `--force-all=false` | `force_all = False` |
| repeated option | `--tag a --tag b` | `tag = ["a", "b"]` |
| the option last, needing a value | `--name` | **error**: `option --name needs a value` |
| the option last, and `--` before it | `-- --json` | **error**: `unknown option --json` |

A command's flag is its parameter name with `--` in front of it, and `_` becomes `-`:
`force_all` is `--force-all`. **A command may not declare a flag whose spelling is a
root flag's.** `yes: bool = Option(False)` is refused at startup with
`input 'yes' would become --yes, which is a root flag` — the constant is
`GLOBAL_SWITCHES` ∪ `GLOBAL_ALIASES` ∪ `GLOBAL_VALUE_FLAGS`, and the refusal names the
parameter, not just the flag, because the fix is to rename the parameter.

### 2.1 Negation

A `bool` option is *negatable*: `--force-all` sets it true, `--no-force-all` sets it
false, and `--force-all=false` (the value must convert as a boolean) is rewritten to
`--no-force-all` before parsing. `--force-all=true` is rewritten to `--force-all`. A
value that does not convert as a boolean is a usage error, and it is reported in the
place the flag was written — not later, as an argparse failure about the rewritten
flag.

A **required** option cannot be negated: `--no-<required>` is a usage error reading
`--flag is required and cannot be false`.

### 2.2 Repetition

An option is repeatable when its annotation is a sequence or collection
(`tag: list[str]`). Each occurrence appends one item, and each item is converted
individually, so `--tag a --tag b` gives `["a", "b"]`. A non-repeatable option given
twice keeps the **last** value: `--times=4 --times 5` is `times = 5`, and it is not an
error.

### 2.3 Short flags

The framework declares no short flags of its own except `-h` (below) and `-y`
(an alias of `--yes`). A single dash and one letter is therefore an ordinary unknown
option: `demo show -x` is `unexpected argument '-x'`. **Bundling is not part of the
grammar** — `-abc` is not `-a -b -c`, and there is no table of POSIX single-letter
meanings to inherit. That is deliberate: it is the one area where grep-style CLIs and
`getopt`-style CLIs disagree most, and this framework takes neither side.

## 3. `--` and the words after it

The first `--` ends the option region. Everything after it is a *value*, never an
option word:

```text
demo calc 2 -- -3        ->  n = 2, then an extra word "-3" -> unexpected argument '-3'
demo show -- --json      ->  the value for a positional; here, "unknown option --json"
                          (the command has no positional to take it)
```

`--` also ends the help search and the walk: a `--help` after it is a value, not a
request.

## 4. Negative numbers

A token beginning with `-` is a value, not an option, **when it looks like a negative
number**: `-5`, `-.5`, `-3.0e9`. The test is `-.?\d` at the start of the token.

```text
demo calc -5             ->  n = -5
demo calc --times -4 2   ->  times = -4, n = 2
```

so a positional may be negative without the caller having to write `--`. A token
beginning with `-` that is *not* a number is an option word; if no option has that
spelling it is refused like any unknown option. There is no rule that a value must be
quoted to start with a dash — the `--` of §3 is the way to pass a literal `-x`.

## 5. Arity

- A command takes as many positionals as it declares, in the order it declares them.
  One too many is `unexpected argument '9'`; one too few is `missing <n>`.

- An option takes exactly one value, except a repeatable one, which takes one per
  occurrence. `--set` is the one option a command never declares: see §7.

- A positional that is not required (it has a default) cannot exist: `_positional()`
  makes "has a default" mean "typed after a flag". A `bool` is never positional. So
  `n: int = Argument(), /` is the positional and `--times` is the option, and
  `Argument(0)` on a parameter that is not keyword-only is a *startup* error naming
  `Option`:
  - `Argument(...) declares a value typed by position, but 'n' would be --n: use Option`
  - `Option(...) declares a value typed after 'n', but 'n' would be positional: use Argument`

  The misplaced one is refused when the app is built, not when the line is parsed.

### 5.1 The variadic positional

A positional declared as a sequence -- `args: list[str] = Argument(), /` -- is
**the rest of the line**: zero or more words, in order, after the command's own
options. It is a *different input* from a repeatable option, which is the same
spelling and takes one word per occurrence.

```text
demo forward a b c        ->  args = ["a", "b", "c"]
demo forward              ->  args = []            (never "missing"; never required)
demo forward ps -a        ->  args = ["ps", "-a"]
demo forward -v           ->  refused: -v stands before the rest of the line
demo forward ps -- -c     ->  args = ["ps", "-c"]
demo forward -- -c        ->  args = ["-c"]        (the rest may begin under --)
```

The rule is **positional**, not lexical, and it exists because a wrapper cannot
declare the flags of the tool it wraps:

- before the variadic's first word, a token beginning with `-` is an option of this
  command, and one it does not declare is refused;
- from the first word on, every token is a word of the variadic, an option word
  included.

Two consequences a second parser must reproduce:

1. **Root flags are not words.** `--json`, `--dry-run`, `--set`, `--help`, `--table`,
   `--debug`, `--yes` and the rest of §7 are taken wherever they stand, before the
   variadic's words or among them. They have no other spelling, so a variadic that
   could swallow them would make `demo forward ps --json` silently stop being JSON.
   A variadic can never make an option "closed": no word can follow it, so there is
   no later position for the root flag to have been meant at.
2. **A variadic must be the last positional.** Nothing may follow the rest of the
   line, so a command declaring one before another positional is refused when the
   app is built: `'args' takes every word left on the line, so nothing may follow
   it: then does`.

## 6. Precedence: argv, then env, then the default

For an input declared with `env=`, the value comes from the **first** of these that
supplies one:

1. the command line;
2. the environment variable, if it is set **and not empty**;
3. the declared default.

An environment variable set to the empty string is treated as unset, and falls through
to the default. That is a decision, not an accident: `FOO= demo` is how a shell
*says nothing*, and turning it into `""` would make it impossible to write a wrapper
that clears a variable without unsetting it. A caller that genuinely wants the empty
string passes `--flag=`.

Verified: with `NARTHEX_T=9`, `demo greet` prints `hi 9`; with `NARTHEX_T=` it prints
`hi world` (the default); unset, the same.

Precedence is per input, not per line: an input given on the command line does not
change where another input's value comes from. Where each value came from is recorded
separately (`source`: `default`, `env`, `argv` — see task 44) and is part of the IR
and of `--json` output, so a caller can tell *why* it got what it got.

## 7. Root flags

These are the flags the walk recognises, and the only ones a command may not spell for
itself.

| Flag | Kind | Effect |
|---|---|---|
| `--json` | switch | one JSON document per record, and JSON for help and errors |
| `--dry-run` | switch | the plan records its steps instead of doing them |
| `--no-input` | switch | a prompt is never shown; a missing value is a usage error |
| `--yes`, `-y` | switch | every confirmation is answered yes |
| `--debug` | switch | tracebacks are shown, not the error tree |
| `--no-color` | switch | no ANSI escapes, whatever the terminal is |
| `--set KEY=VALUE` | value, repeatable | overrides a setting (see below) |
| `--help`, `-h` | switch | the help of the node the line names |
| `--version` | switch | `NAME VERSION` and exit 0, before anything runs |

A root *switch* is taken wherever it stands; `--version` is read the way `--help`
is, from the root's declaration alone, so it never constructs a provider and a
launcher can answer it from the manifest (doc-15, F004). It is not in the IR: a
version is a fact about the release, not about the tree (§9.8 of doc-19). An app
that names no version prints `NAME unknown`.

`--set` takes `KEY=VALUE` as **one** word or as two, and the `=` is mandatory:
`--set a=1` and `--set=a=1` both work; `--set a` is
`--set needs key=value, not 'a'`. Repeating it merges, last one wins per key.

`--help` and `-h` **win over everything**: a help flag anywhere before `--` prints the
help of the node the words before it name, and nothing is run. So `demo greeting -h`
is the help of `greeting`, and `demo -h` is the help of the root. With `--json`, the
help is a JSON object instead of text (§ of the IR spec: it is built from the node,
never from a template, so it needs no dependency).

## 8. Unknown options, and the suggestion

An option the run does not have is a usage error that names it and, when it is close
enough to something real, says what it nearly was:

```text
demo --jsno calc 2   ->  unknown option --jsno; did you mean --json?
demo --timse 3       ->  unknown option --timse
demo calc  --timse 3 ->  unknown option --timse
```

The matching rule is `difflib.get_close_matches(word, candidates, n=1, cutoff=0.75)`
— the same function and the same cutoff the command names use:

- **unknown command**: candidates are the command names and sub-app names under the
  node the walk reached; `demo clac` is
  `unknown command 'clac' under demo; did you mean 'calc'?`.
- **unknown option before a command**: candidates are the root flags only, because
  that is all that can stand there; the message ends with
  `... the root flags are listed in --help, and a command's own options go after its name`.
- **unknown option after a command**: the command's own parser names it, without a
  suggestion when argparse has none.

One cutoff everywhere is the point: a typo is answered the same way whichever kind of
word it was made in.

## 9. Secrets never appear in an error

A word that is no input of the command is echoed as `unexpected argument 'word'` —
**unless every input the word could have been meant for is a secret.** Then the word
is not echoed at all, and the refusal says where values go:

```text
unexpected argument; a value given on its own belongs after the flag that takes it (--token)
```

The reasoning is the same as the linter's `secret-on-the-command-line` rule (task 22):
an argument given in the wrong place is still the secret's value, and the error text
goes to a log or a screenshot.

## 10. What is not in the grammar, on purpose

- **Abbreviations.** `allow_abbrev=False`: `--tim` is not `--times`. An abbreviation
  that is accepted is a compatibility promise forever, and one that silently changes
  meaning when a new option is added is worse than none.
- **Bundling.** §2.3.
- **Option values from a prompt during parsing.** A prompt happens after parsing, in
  the resolver; the grammar never reads stdin. `--no-input` therefore cannot change
  how a line parses, only whether a missing value is asked for.
- **A command inside a command's options.** `demo calc --times 3 -- calc 4` is not a
  thing; the walk stops at the first command.

## 11. The invariants a second parser must reproduce

Stated as properties, so that they can be tested rather than eyeballed. They *are*
tested: `tests/runtime/test_grammar.py` generates lines and asserts each one, so the
Rust port can be judged against the same file. Writing it on 2026-12-03 found five
places where this document and the code disagreed, and four real bugs in the code —
each noted at the invariant below.

1. **Order-independence of root flags.** For any line, moving a root flag to any
   position before the command word does not change the parse. A root *value* flag
   (`--set k=v`) moves with its value.
2. **Help dominance.** If a help flag appears before `--`, the result is help, whatever
   else is on the line, and whatever is wrong with the rest of it.
3. **First `--` splits.** `[options] -- [values]`, and nothing after the `--` is
   interpreted as an option. On a command with a variadic, the `--` is not a word of
   it: the words are what stands on either side of it, in order.
4. **Negative-number values.** A token matching `-.?\d` is a value, never an option.
5. **Empty env is unset.** Precedence is argv, then a non-empty environment value,
   then the default.
6. **One matcher, two cutoffs.** Every suggestion comes from `near` in
   `core/reflect.py`: **0.75 for names** (a command, a flag) and **0.6 for values**
   (a choice, an enum). A value is a short word whose prefix is most of it, so
   `stage` should reach `staging`; an option name that close to a real one is as
   likely a different flag. Corrected 2026-12-03: this said "0.75 everywhere", which
   the code never did.
7. **A refusal names the fix.** Unknown command → the nearest name. An option the
   command does not declare → the flag it nearly was, else the list of its own
   options. Misplaced `Option`/`Argument` → the other one. A flag colliding with a
   root flag → renaming the parameter. `--set` without `=` → `key=value`.
8. **A secret is not echoed**, in an error, a record, the IR or help. A secret *may*
   be typed on the line: that is a `narthex check` finding, not a refusal, because the
   framework cannot unsay the shell history and `ps`. Corrected 2026-12-03: this
   implied a run-time refusal, and none exists.
9. **A variadic begins at its first word and never ends.** Once a command with one
   has taken a word, every later token is a word of it, an option word included,
   unless it is a root flag of §7. Before that word, an option the command does not
   declare is refused (§7) -- short options included, which is what `forward -a a`
   is: a refusal, not a line whose `-a` was quietly dropped.
