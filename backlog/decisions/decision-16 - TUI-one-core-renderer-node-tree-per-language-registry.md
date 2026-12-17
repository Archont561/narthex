---
id: decision-16
title: 'TUI: one core renderer, node tree, per-language registry'
date: '2026-12-03T22:58:32Z'
status: proposed
---

# Context

<!-- SECTION:CONTEXT:BEGIN -->
Custom TUI components have to be written in the author's language, but the shell, the generated screens and the terminal handling should be identical everywhere.
<!-- SECTION:CONTEXT:END -->

# Decision

<!-- SECTION:DECISION:BEGIN -->
ratatui in the core is the drawing layer. A component is host code that returns a serialisable node tree with stable ids and theme tokens; state stays in the host and effects go through commands. The core owns the terminal, input, focus, layout, diffing and the standard widgets. Native leaves (a ratatui widget in Rust, a cell canvas or styled runs elsewhere) are escape hatches. A native-toolkit backend is optional and later.
<!-- SECTION:DECISION:END -->

# Consequences

<!-- SECTION:CONSEQUENCES:BEGIN -->
Generated screens are written once. Python and TypeScript authors get the node vocabulary rather than Textual or Ink widgets. The core stays usable as a library for anyone who prefers a native toolkit.
<!-- SECTION:CONSEQUENCES:END -->

# Alternatives

<!-- SECTION:ALTERNATIVES:BEGIN -->
A shell per language on Textual, Ink and ratatui (three implementations that drift). Bring-your-own TUI only (no generated screens).
<!-- SECTION:ALTERNATIVES:END -->
