#![allow(unused)]

use narthex_macros::command;

#[command]
async fn show() -> Result<(), ()> {
    Ok(())
}

fn main() {}
