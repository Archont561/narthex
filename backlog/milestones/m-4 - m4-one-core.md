---
id: m-4
title: "M4 One core"
---

# Description

Weeks 23–30. The Python engine is replaced by the Rust core through PyO3; abi3 wheel, console script, CI matrix and the launcher fast path.

# Reconciliation

Reopened 2026-12-18 under decision-28: the Python engine is replaced by the
Rust core through PyO3, which is what this milestone's description always
said. The wheel, console-script, CI-matrix and launcher tasks (39-42) are live
again; 42 ships as a native binary beside the extension.

*History:* dropped under decision-27, when narthex was Python only and no Rust
code existed in the workspace; kept as the record of that interval.
