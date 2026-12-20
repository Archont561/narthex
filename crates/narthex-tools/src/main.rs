//! The `narthex` command as a crate (task-68) -- scaffold.
//!
//! This binary mirrors the console script `packages/narthex-tools` ships
//! (`narthex = "narthex_tools.cli:main"`) and is written as a consumer of
//! the public `narthex` surface, never of `narthex-core` directly.
//!
//! It stays a stub until the authoring API lands: `main` becomes
//! `fn main() -> ExitCode { narthex::run::<ToolsApp>() }` (doc-30 §1) once
//! the builder and runner exist (task-35) behind the metacrate's `cli`
//! feature (task-67), with `ToolsApp` registering its commands through the
//! builder rather than raw argv handling (task-68 AC#2).

fn main() {
    // The runner lands with task-35/task-67; there is nothing to dispatch yet.
}
