//! The process entry, as a subprocess runs it (task-35 AC#2): `run`
//! answers this process's line with the run's own exit status — a
//! command that runs exits 0, a line nothing admits exits 2.

use std::process::ExitCode;

use narthex::serde_json::json;
use narthex::{App, Application, Command};

/// The application `smoke` runs: one command, no dependencies.
struct Smoke;

impl Application for Smoke {
    fn app() -> App {
        App::builder("smoke")
            .command(Command::new("greet").summary("Say hello.").handler(
                "smoke",
                "greet",
                |_| async { Ok(json!("hi")) },
            ))
            .build()
    }
}

fn main() -> ExitCode {
    narthex::run::<Smoke>()
}
