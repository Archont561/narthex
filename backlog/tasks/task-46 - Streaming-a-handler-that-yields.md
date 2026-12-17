---
id: TASK-46
title: 'Streaming: a handler that yields, one record per yield'
status: Done
assignee: []
created_date: '2026-12-03T00:00:00Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - python
  - runtime
milestone: m-1
dependencies: []
priority: high
type: task
ordinal: 46000
---

# Description

A handler could not stream: `@app.cmd` refused a generator outright (`a handler
may not be a generator; write each record with ctx.output`), and the same was
refused again in the return annotation. The mechanism to stream already
existed -- `Invocation.emit` writes and flushes one record per call, and MCP
collects every record into the tool result -- so the refusal was the only thing
between a generator and the wire.

The design is `backlog/docs/doc-22 - Streaming-a-handler-may-yield.md`: yields are records, written as
they are produced, and the generator is closed on the way out.

# Acceptance criteria

- [x] #1 A sync generator handler runs; each yield is one record, written and flushed as produced
- [x] #2 The same for `async def` with `AsyncIterator[T]`
- [x] #3 A stream that fails partway exits non-zero and keeps the records already written
- [x] #4 A generator must annotate `Iterator[T]`/`AsyncIterator[T]`; an unannotated one is refused at declaration
- [x] #5 `Return.record` is the shape one record is rendered by; `Return.is_stream` is no longer a problem
- [x] #6 Scenarios in `features/app/invoke.feature`, tests in `tests/test_app.py`
- [x] #7 `--dry-run` and MCP are unchanged: the plan is one record, and MCP already collects them all

# Reconciliation

Built 2026-12-03 as item 3 of the five defects. `is_stream` moved to
`core/reflect.py` beside `is_sequence`, so the declaration and the annotation
agree by construction.
