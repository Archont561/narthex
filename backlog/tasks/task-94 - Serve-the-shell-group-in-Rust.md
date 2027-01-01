---
id: TASK-94
title: Serve the shell group in Rust
status: To Do
assignee: []
created_date: '2026-12-31T00:00:00Z'
updated_date: '2026-12-31T00:00:00Z'
labels:
  - rust
  - api
  - conformance
milestone: m-8
dependencies: []
documentation:
  - backlog/docs/doc-30 - Rust-authoring-parity-crates-features-and-macros.md
  - backlog/docs/doc-13 - One-Rust-runtime-three-authoring-experiences.md
priority: high
type: feature
ordinal: 75800
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Every root's IR carries a `shell` service group, and for a Rust binary the group
is a promise with nothing behind it. `crates/narthex/src/app.rs` mounts it with
four commands and a session:

- `shell completion <shell>` and `shell completions <directory>`
- `shell install <shell>` and `shell uninstall <shell>`
- the group's own command, which opens an interactive session

Each is declared with `.located("narthex.shell.commands", ...)`, and the doc
comment on `Command` states the rule the declaration follows: a command without
a body is one whose body "lives for a host that owns it elsewhere". In a Python
app the host is the Python service, and the crossing works. In a Rust binary
there is no such host, so `myapp --help` lists a session and four completion
commands, and running any of them fails.

The reference implementation is `packages/narthex/src/narthex/shell/`: the
command bodies in `commands.py`, the script generation in `complete.py`, the
shell kinds in `kinds.py`, the models in `models.py`, the ports in `ports.py`,
the service in `service.py` and the session in `session.py`, with the script
templates beside them. The parity row is `service.shell-completion` in
`conformance/feature-matrix.json`, classified `python_host`.

The work is to make the Rust host serve the group, so that a Rust app answers
its own declarations. Nothing here changes the Python service, and the output
must stay byte-identical to it, because a completion script is compared by a
shell, not by a reader.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 `myapp shell completion bash`, `zsh`, `fish` and `powershell` print the same script as the Python service does for the same application and the same overrides, compared byte for byte in a conformance step rather than by inspection
- [ ] #2 `myapp shell completions <directory>` writes every shell's script plus the README, with the same file names and contents as the Python service
- [ ] #3 `myapp shell install <shell>` writes the script where that shell loads it and `myapp shell uninstall <shell>` removes it, on the same paths the Python service uses, including the refusal when the shell cannot be detected
- [ ] #4 `myapp shell` with no sub-command starts a session with the same parsing, hooks, prompts and output as the command line; piped lines run as a script without a prompt; `exit`, `quit` and end of input leave it
- [ ] #5 A Rust binary no longer declares a command whose only body is located in `narthex.shell.commands`; whatever remains Python-side is recorded as a classified row in `conformance/feature-matrix.json` with a reason, per TASK-98
- [ ] #6 The session's terminal behaviour is exercised through the `Host` streams port rather than a real terminal, so the test is deterministic in CI and on every supported platform
<!-- AC:END -->

# Notes

The session is the part that will decide the shape of the task. The Python
service takes its streams from the host, and the Rust CLI host must expose the
same seam; if the core's `Host` trait has no streams port, this task adds one
rather than teaching the session to reach for `std::io::stdin` directly.

`crates/narthex-core/src/argv/walk.rs` already answers completion cursors for a
parsed argv, and `crates/narthex-core/src/argv/cursor.rs` names the native half
of that contract. The scripts themselves, and the shell-specific quoting around
them, are what the Python templates own today.

# Dependencies

One crate, and it is the only one milestone m-8 adds: `rustyline` with default
features off, behind a `session` feature on the `narthex` facade. The
completion scripts need no crate at all -- doc-32 section 3 rules out
`clap_complete` because it requires clap and the IR already is the command
tree -- but the session's in-session history, arrow keys and TAB completion
have no std equivalent, and hand-rolling `termios` is the ioctl zone doc-32
forbids.

The entry arrives with the code, not before it: the workspace counts a
dependency nothing reads as a warning, which is why `terminal_size` sits in
`[workspace.dependencies]` unresolved while this task's crate cannot. The
moment it does land, the airlock follows in the order doc-32 section 6 records:
`cargo-lock` writes `Cargo.lock` back to the branch, `isolock-plan` re-derives
the plan and the ingest pins, and `isolock.yml` publishes the payloads for the
`cargo` registry and then the profile.

Templates stay `format!`-built until they outgrow it; `minijinja` is doc-32's
fallback for that day, not a starting point.
