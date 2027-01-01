#![allow(unused)]

use narthex_macros::{command, commands};

struct Demo;

#[commands]
impl Demo {
    #[command(effets = "read")]
    async fn show() -> Result<(), ()> {
        Ok(())
    }
}

fn main() {}
