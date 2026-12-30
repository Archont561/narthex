use std::process::Command;

const BINARY: &str = env!("CARGO_BIN_EXE_cargo-narthex");

fn run(args: &[&str]) -> std::process::Output {
    Command::new(BINARY)
        .args(args)
        .output()
        .expect("run the cargo-narthex binary")
}

#[test]
fn the_version_command_runs_through_the_authoring_api() {
    let output = run(&["version"]);
    assert!(
        output.status.success(),
        "stderr: {}",
        String::from_utf8_lossy(&output.stderr)
    );
    let stdout = String::from_utf8(output.stdout).expect("version output is UTF-8");
    assert!(
        stdout.contains(env!("CARGO_PKG_VERSION")),
        "stdout did not contain the package version: {stdout:?}"
    );
}

#[test]
fn cargo_dispatcher_prefix_is_not_a_command() {
    let output = run(&["narthex", "version"]);
    assert!(
        output.status.success(),
        "stderr: {}",
        String::from_utf8_lossy(&output.stderr)
    );
    let stdout = String::from_utf8(output.stdout).expect("version output is UTF-8");
    assert!(
        stdout.contains(env!("CARGO_PKG_VERSION")),
        "stdout did not contain the package version: {stdout:?}"
    );
}

#[test]
fn help_declares_the_version_command() {
    let output = run(&["--help"]);
    assert!(
        output.status.success(),
        "stderr: {}",
        String::from_utf8_lossy(&output.stderr)
    );
    let stdout = String::from_utf8(output.stdout).expect("help output is UTF-8");
    assert!(
        stdout.contains("version"),
        "help omitted version: {stdout:?}"
    );
    assert!(
        stdout.contains("The installed version of narthex."),
        "help omitted the command summary: {stdout:?}"
    );
}
