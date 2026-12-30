//! Process-entry adapter for the Cargo subcommand.

use std::process::ExitCode;

/// Run an application with the same Cargo dispatcher argument handling as the
/// original binary entry point.
pub(crate) fn run<A: narthex::Application>() -> ExitCode {
    let mut argv: Vec<String> = std::env::args_os()
        .skip(1)
        .map(|arg| arg.to_string_lossy().into_owned())
        .collect();
    // Cargo passes the subcommand name as the first argument. Direct
    // `cargo-narthex` invocation does not include that dispatcher prefix.
    if argv.first().is_some_and(|arg| arg == "narthex") {
        argv.remove(0);
    }
    narthex::run_with_args::<A>(&argv)
}
