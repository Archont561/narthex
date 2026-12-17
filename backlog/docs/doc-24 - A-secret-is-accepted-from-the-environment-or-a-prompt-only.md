---
id: doc-24
title: 'A secret is accepted from the environment or a prompt only'
type: decision
created_date: '2026-12-10T00:00:00Z'
updated_date: '2026-12-10T21:23:14Z'
---

# A secret is accepted from the environment or a prompt only

<!-- Moved from the flat tree's `NOTE-secret-from-argv.md` on 2026-12-10, unchanged. -->

That criterion is the last one standing between task 22 and done, and it says
something the framework does not do. This note is what I found and the choice
it needs, because it is a change to a *security promise*, not a bug fix.

## What the code does today

A `Secret[T]` input is accepted from all four sources, with `token` first:
the flag on the command line, the environment variable named by `env=`, the
default, the prompt. So `myapp deploy --token s3cret` works, and the value is
masked everywhere the framework writes -- help, the IR, records, the error
report, and the plan's step text (a `Secret` formats to `********`).

Two scenarios already pin that: `features/app/secret.feature` runs
`--json deploy s3cret` and asserts the value is absent from the output. So argv
acceptance is not an accident of the new code; it is what the existing tests ask
for.

## What the criterion would change

Reading it strictly, a secret would arrive only from `env=` or a prompt, and a
`--token` on the command line would be **refused** -- or the option would not be
generated at all. The reason is real and not about the framework's output: an
argv value is visible in `ps`, in the shell history, and in the
`--record run.json` bundle that doc-12 §5.2 proposes, which captures argv with
"secrets redacted **by type**" -- a redaction that has to exist precisely
because the value is there.

## The three ways this can go

1. **Refuse argv for a `Secret` input.** `--token` becomes a usage error naming
   `env=` or the prompt. Honours AC2 to the letter. Breaks the existing
   `--json deploy s3cret` scenario and every app that types a secret today --
   including the ones whose tests are in this repo.
2. **Accept it, refuse to *echo* it, and say so.** What the code does now. AC2
   is then read as "a secret may *only* arrive from these, and not from an
   interactive echo" -- but the words do not say that, so this is my
   interpretation, not the criterion's.
3. **Accept it, and warn.** A secret given on the command line works, and the
   app is told (a finding from `narthex check` when a `Secret` input has a flag
   and no `env=`, so the fix is a one-line change at authoring time rather
   than a refusal at run time).

I did not pick one. (1) is a breaking change to a documented, tested promise and
should be the user's call; (2) is what ships today; (3) is additive and the
cheapest way to move authors toward `env=` without breaking anyone.

Everything else in task 22 is met: `Secret` has been done since §16, env binding
and provenance were task 44 and are now built.
