# A wrapper

`dockerish` is a thin skin over one other command line. It is the smallest useful
app that needs the *variadic* positional: `args: list[str]` as a positional takes
every word left on the line, so the wrapper never has to declare the flags of the
tool it wraps.

```console
$ dockerish run ps -a          # the tool prints its own output, live
CONTAINER ID   IMAGE   ...
$ dockerish run ps -a | wc -l  # the tool's lines, and none of the wrapper's
$ dockerish run ps -a 2>&1 >/dev/null
$ docker ps -a                 # (the wrapper's one line, on stderr)
```

## The three things a wrapper must get right

### Every word reaches the tool, unchanged

```python
@app.cmd
def run(
    ctx: AppContext[Any],
    args: list[str] = Argument(),
    *,
    tool: str = Depends(get_tool),
    streams: tuple[IO[str] | None, ...] = Depends(get_streams),
    quiet: bool = Option(False, help="Do not say which command is being run."),
) -> None:
    """Run the wrapped tool with every word after this one."""
```

`list[str]` **as a positional** is a variadic: the rest of the line, in order, and
possibly empty. That last part matters — `dockerish run` is a sensible request
("run the tool with no arguments"), so the input is never `[required]`:

```console
$ dockerish run --help
usage: dockerish run [options] ARGS

arguments:
  ARGS ...                     (the rest of the line, and never required)

options:
  --quiet, --no-quiet          Do not say which command is being run.
```

The rule is positional: **before** the first word, an option is the wrapper's own and
an undeclared one is refused; **once the first word is in**, every word after it is
the tool's, even one that starts with a dash. A wrapper cannot declare Docker's flags,
and refusing `-a` would make the wrapper useless.

```console
$ dockerish run -x          # before the words: not this app's option
dockerish:
└── error: unexpected argument '-x'
$ echo $?
2
$ dockerish run ps -a       # after the first word: the tool's flag, passed on
```

The exception is a flag of the *framework* — `--json`, `--dry-run`, `-h`. Those have
no other spelling, so `dockerish run ps --json` is JSON and the tool never sees it.
`--` still works, and is the way to hand a dash-word to the tool before the line has
begun: `dockerish run -- -x` sends `-x` to the tool.

Two spellings look alike and are not: a `list[str]` **positional** takes every word,
while a `list[str]` **option** takes one word per occurrence (`--tag a --tag b`).

### The exit status is the tool's

```python
if ran.exit_code != 0:
    exit_like(ran.exit_code)  # raise SystemExit(n)
```

`SystemExit` passes through the engine untouched: no error report, no code of its
own. This is the part that is easy to get wrong. `grep` exits 1 when it found nothing
and 2 when it could not run; a wrapper that answers 1 to both has thrown away the
distinction its callers script against.

```console
$ dockerish run --quiet ps -a      # the tool exits 1
$ echo $?
1
```

What *is* the app's own failure is a tool that is not there: that never reached the
tool, so it is a usage error, with exit code 4 and a hint.

```console
$ DOCKERISH_TOOL=nope dockerish run ps
dockerish:
├── error: there is no 'nope' on PATH
└── hint: install it, or set DOCKERISH_TOOL to the binary you meant
```

### The bytes are the tool's bytes — and they are live

The tool inherits this process's streams. Not a copy of them taken at the end: the
same descriptors, so a progress bar draws on a terminal, a pipe stays a pipe, and a
question the tool asks is read from the user who is there to answer it.

```python
def get_streams(host: Host = Depends(get_host)) -> tuple[IO[str] | None, ...]:
    """(out, err, stdin) for the wrapped tool: inherited when they are the process's own."""
    return _attached(host.stdout or host.stderr), _attached(host.stderr), _attached(host.stdin)
```

The framework's own answer to "my command *is* the terminal" is `get_host`: a
dependency that hands a handler the invocation's host, streams and all. `_attached`
is then six lines and holds the whole idea: a command line's stdout *is* the
process's stdout, so `None` ("inherit") is the honest thing to pass; a test's stdout
is a buffer, which no child process can be given, so that one is read back and
written into it. One code path for a terminal, another for a test, and the tests
below run the second.

The wrapper itself adds only lines for a human, and puts them on **stderr** — the
banner on stdout would be a line `dockerish run ps | wc -l` counts.

`run` returns `None` for the same reason. A record returned from a handler is
*rendered* — a table on a terminal, TSV on a pipe, JSON under `--json` — so a wrapper
that returned one would print the tool's output and then a report about it.

## A dry run that runs nothing

`run` takes the plan by annotation (`plan: Plan`) and opens it:

```python
with plan:

    def step() -> Ran:
        return run_tool(executable, args, out=out, err=err, stdin=stdin)

    ran = plan.step(f"run {shown}", step)
```

In a real run, `step` runs `run_tool`. In a dry run its body is never called: the
text was already formatted at the call, and the call returns `None`. The tool is
where the side effects are, so a dry run of a wrapper must not start it.

```console
$ dockerish --dry-run run ps -a
would run docker ps -a
$ dockerish --json --dry-run run ps -a
{"dry_run":true,"steps":["run docker ps -a"]}
```

## Running it

From the project root, with the framework importable:

```console
$ PYTHONPATH=. python -m dockerish --help
$ PYTHONPATH=. python -m pytest examples/wrapper
```

`DOCKERISH_TOOL` names the binary to wrap, which is how the tests run a stand-in
instead of Docker. The fixture is three lines of Python that reports its words on
stdout and stderr and exits as told — a wrapper's test needs a *tool*, not a mock of
one.

## What the framework did not decide

- **Streams.** The framework gives you the invocation's host (`get_host`, as a
  dependency) and no opinion about what to do with its streams. This example hands
  them on.
- **Exit codes.** `SystemExit(n)` is a passthrough. Turning the tool's status into
  this app's could be right for another app; for a wrapper it would be a lie.
- **What a flag means.** The framework parses this app's line, and once the rest of
  the line has begun it stops judging -- the tool's flags are the tool's.
- **When to capture.** This example captures only when the caller's stream cannot be
  inherited, which is what a test needs. A wrapper that must read the tool's output
  before deciding (to log it, say) would capture always, and give up streaming.
