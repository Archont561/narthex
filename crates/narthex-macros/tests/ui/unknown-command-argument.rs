#![allow(unused)]

use narthex_macros::{command, commands};

struct Demo;

#[commands]
impl Demo {
    #[command(effects = "read")]
    async fn show() -> Result<(), ()> {
        Ok(())
    }
}

fn main() {}
