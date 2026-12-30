//! The authoring surface used by the `narthex-tools` binary.
//!
//! The command declaration uses the TASK-36 attribute macros, whose expansion
//! remains a builder call. App metadata stays on the explicit builder so the
//! package version continues to come from Cargo rather than a duplicated
//! literal. The binary is a consumer of the public `narthex` API, never of
//! `narthex-core` directly.

use narthex::failures::Failure;
use narthex::serde_json::{Value, json};
use narthex::{App, Application, Commands, commands};

/// The command-line application shipped by `narthex-tools`.
pub struct ToolsApp;

#[commands]
impl ToolsApp {
    /// The installed version of narthex.
    #[command]
    async fn version(&self) -> Result<Value, Failure> {
        Ok(json!(env!("CARGO_PKG_VERSION")))
    }
}

impl Application for ToolsApp {
    fn app() -> App {
        <Self as Commands>::commands(
            App::builder("narthex")
                .version(env!("CARGO_PKG_VERSION"))
                .help("Build command-line tools: check one, start one, run one."),
        )
        .build()
    }
}
