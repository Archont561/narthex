#![allow(unused)]

use narthex_macros::{command, commands};

struct Demo;

#[commands]
impl Demo {
    #[command]
    async fn show() -> Result<u32, ()> {
        Ok(0)
    }
}

fn main() {}
