---
id: doc-22
title: 'Streaming: a handler may yield'
type: specification
created_date: '2026-12-10T00:00:00Z'
updated_date: '2026-12-10T21:23:14Z'
---

# Streaming: a handler may yield

<!-- Moved from the flat tree's `PROPOSAL-streaming.md` on 2026-12-10, unchanged. -->

Status: proposal for item 3 of the five. Written before the code, so the shape
can be argued with before it is built.

## Today

- `@app.cmd` refuses a generator outright — `a handler may not be a generator;
  write each record with ctx.output` (`core/declarations/command.py:190`).
- `Return.is_stream` refuses the same thing said in the annotation
  (`-> Iterator[Invoice]`), with a different message.
- `ctx.output(value)` already writes **and flushes** per call
  (`Invocation.emit`), so a handler that loops and calls it *is* streaming
  already — correctly formatted, buffered per record, cancelled at the usual
  boundaries.
- MCP already collects every record into the tool result
  (`mcp.py:_result`), so a many-record command works over MCP today.

So streaming is not new machinery. It is **a refusal to remove**, plus the
semantics that come with it.

## Decision 1 — what is written, and when

A generator handler yields values; each yielded value is one record, written as
it is produced, exactly as if the handler had called `ctx.output` for it. Return
yields; do not return values. A generator that also `return`s a value is a
`StartupError` — there is no second record to write, and silently dropping it
would hide a bug.

```python
@app.cmd
def invoices(ctx: Ctx, limit: int = 10) -> Iterator[Invoice]:
    """Each invoice as it is read."""
    for row in db.stream(limit):
        yield row            # written here, flushed here
```

A handler that is a generator and annotates its return as `Iterator[X]` is the
normal case. An **unannotated** generator (`-> None` or no annotation) is
refused: which shape renders each record is the renderer lookup key, and `None`
cannot say. That is the same reason `ctx.output(..., shape=...)` exists.

## Decision 2 — what a stream is not

- **Not a return value.** `r = await run(app, ["invoices"]); r.records` holds
  every record, as today. Code that wants the whole result gets the whole
  result; the CLI user got it incrementally. Both, without a second API.
- **Not a different exit path.** An error halfway through exits non-zero, and
  the records already written stay written. That is the point of streaming:
  a caller that reads the pipe sees progress, and the exit code says whether it
  finished.
- **`--dry-run` is unchanged, and it does not mean "do not run".** The handler
  runs; what a dry run defers is each effect the handler wraps in
  ``with ctx.dry_run() as plan:`` — that block records a step instead of doing
  it, and the plan is written as one record. A generator handler is therefore
  in exactly the same position as any other: what it yields, it yields, unless
  the effect producing each record is itself inside a plan block. That is the
  app author's call, per effect, and it is the same call `narthex new` makes.

## Decision 3 — cancellation

A stream may be long. Between records the handler checks `ctx.cancelled` — as
any long loop does today — and a `KeyboardInterrupt` inside the generator
propagates the usual way (exit 130). The generator is closed on the way out:
`engine._run` closes it in a `finally`, so a database cursor in the handler's
`finally` runs even when the record loop was interrupted. No new cancellation
API.

## Decision 4 — what the linter says

Nothing new: a generator with no annotation is already refused at declaration
time by the same `problems()` path, so `narthex lint` and startup agree by
construction.

## What changes

| Where | Change |
|---|---|
| `core/declarations/command.py` | drop the generator refusal; refuse an unannotated generator instead |
| `core/declarations/base.py` | `Return.is_stream` stops being a problem and becomes the shape each record is rendered by |
| `runtime/engine.py` | after the call, if the result is a generator, iterate it and `emit` each value |
| `features/app/invoke.feature` | a stream writes each record as it is produced |
| `PROPOSALS-v3.md` | the line that says a handler may not be a generator changes |

Everything else — `emit`'s flush, MCP's record collection, `narthex.testing`'s
records — already does the right thing with more than one record.
