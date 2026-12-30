//! The authoring surface used by the `narthex-tools` binary.
//!
//! The binary is a consumer of the public `narthex` API: declarations are
//! assembled with the builder and the process entry runs that same app. The
//! first command is deliberately small so this crate also dogfoods the
//! handler and runner seams without pulling in another workspace crate.

use narthex::serde_json::json;
use narthex::{App, Application, Command};

/// The command-line application shipped by `narthex-tools`.
pub struct ToolsApp;

impl Application for ToolsApp {
    fn app() -> App {
        App::builder("narthex")
            .version(env!("CARGO_PKG_VERSION"))
            .help("Build command-line tools: check one, start one, run one.")
            .command(
                Command::new("version")
                    .summary("The installed version of narthex.")
                    .handler(module_path!(), "version", |_| async {
                        Ok(json!(env!("CARGO_PKG_VERSION")))
                    }),
            )
            .build()
    }
}
