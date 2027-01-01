#![allow(unused)]

use narthex_macros::{command, commands, depend};

struct Demo;

#[commands]
impl Demo {
    #[command]
    async fn show(#[depend] store: String) -> Result<(), ()> {
        Ok(())
    }
}

fn main() {}
