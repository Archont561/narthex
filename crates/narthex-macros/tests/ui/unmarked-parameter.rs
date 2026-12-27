#![allow(unused)]

use narthex_macros::{command, commands};

struct Demo;

#[commands]
impl Demo {
    #[command]
    async fn show(limit: u32) -> Result<(), ()> {
        Ok(())
    }
}

fn main() {}
