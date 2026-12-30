//! Declarative macros are thin spellings over the same builder and IR APIs.

use narthex::failures::Failure;
use narthex::serde_json::{Value, json, to_string, to_string_pretty};
use narthex::{
    App, Command, Param, argument, conflict, ir, not_found, option, refused, usage_error,
};

fn json_bytes(value: &Value) -> String {
    to_string(value).expect("the IR value serialises")
}

fn manifest_bytes(value: &Value) -> String {
    let mut text = to_string_pretty(value).expect("the IR value serialises");
    text.push('\n');
    text
}

#[test]
fn failure_macros_use_the_decision_seven_codes() {
    let cases = [
        (usage_error!("bad {}", "input"), "usage", "UsageError", 2),
        (refused!("not today"), "refused", "Refused", 3),
        (not_found!("missing"), "not_found", "NotFound", 4),
        (conflict!("busy"), "conflict", "Conflict", 5),
    ];
    for (failure, kind, code, exit_code) in &cases {
        assert_eq!(failure.kind.as_str(), *kind);
        assert_eq!(failure.code.as_str(), *code);
        assert_eq!(failure.exit_code, *exit_code);
        assert!(!failure.foreign, "framework failures stay framework-owned");
    }
    assert_eq!(cases[0].0.message, "bad input");

    let message = String::from("an expression");
    assert_eq!(usage_error!(message).message, "an expression");

    // The constructors themselves remain available without the macros.
    assert_eq!(Failure::usage("direct").exit_code, 2);
    assert_eq!(Failure::refused("direct").exit_code, 3);
    assert_eq!(Failure::not_found("direct").exit_code, 4);
    assert_eq!(Failure::conflict("direct").exit_code, 5);
    assert!(Failure::custom("Custom", 9, "custom").is_ok());
    assert!(Failure::custom("Owed", 2, "not allowed").is_err());
}

#[test]
fn parameter_macros_emit_the_builders_contract_one_data() {
    let from_macros = option!("limit", r#type = "int", default = 20, help = "How many.");
    let from_builder = Param::option("limit")
        .r#type("int")
        .default(20)
        .help("How many.");
    let macro_json = ir!(&from_macros);
    let builder_json = narthex::IntoIr::into_ir(&from_builder);
    assert_eq!(json_bytes(&macro_json), json_bytes(&builder_json));
    assert_eq!(
        json_bytes(&macro_json),
        r#"{"kind":"input","name":"limit","type":"int","positional":false,"flag":"--limit","required":false,"default":20,"choices":null,"help":"How many.","prompt":null,"secret":false,"env":null,"declared":"Option","variadic":false}"#
    );

    let positional = argument!("name", "str");
    let builder = Param::argument("name").r#type("str");
    let positional_json = ir!(&positional);
    let builder_json = narthex::IntoIr::into_ir(&builder);
    assert_eq!(json_bytes(&positional_json), json_bytes(&builder_json));
    assert_eq!(
        json_bytes(&positional_json),
        r#"{"kind":"input","name":"name","type":"str","positional":true,"flag":null,"required":true,"default":null,"choices":null,"help":null,"prompt":null,"secret":false,"env":null,"declared":"Argument","variadic":false}"#
    );

    let raw = ir!({ "kind": "app", "name": "demo" });
    assert_eq!(raw["ir"], 1);
    assert_eq!(raw["name"], "demo");
    let explicit_version = ir!({ "ir": 1, "kind": "app", "name": "demo" });
    assert_eq!(explicit_version["ir"], 1);
}

#[test]
fn ir_macro_matches_the_direct_builder_document() {
    let command = Command::new("show")
        .summary("Show one thing.")
        .param(Param::option("limit").r#type("int").default(20))
        .param(Param::argument("name").r#type("str"))
        .returns("str", &[])
        .handler("demo", "show", |_| async {
            Ok::<Value, Failure>(json!("hi"))
        });
    let command_json = ir!(&command);

    let app = App::builder("demo").command(command).build();
    let builder_json = app.document().to_value()["commands"][0]["command"].clone();
    assert_eq!(json_bytes(&command_json), json_bytes(&builder_json));
    assert_eq!(
        manifest_bytes(&ir!(&app)),
        app.document().to_manifest(),
        "the complete manifest, including its final newline, is byte-identical"
    );
}
