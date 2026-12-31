//! Application-owned command-token conversion on the Rust builder.
//!
//! Converters are registration data beside the IR: they turn one raw token
//! into the JSON value the handler's `FromValue` implementation reads.

#![cfg(feature = "cli")]
#![allow(clippy::result_large_err)]

use std::collections::HashMap;

use narthex::failures::Failure;
use narthex::host::BufferSink;
use narthex::serde_json::{Value, json};
use narthex::{App, Command, FromValue, Line, Native, Param, Schema, arg, run_with};

#[derive(Debug)]
struct Temperature(f64);

impl Schema for Temperature {
    const NAME: &'static str = "Temperature";
}

impl FromValue for Temperature {
    fn from_value(value: &Value) -> Result<Self, Failure> {
        value
            .as_f64()
            .map(Self)
            .ok_or_else(|| Failure::internal(format!("expected Temperature, found {value}")))
    }
}

fn temperature(raw: &str) -> Result<Value, Failure> {
    raw.parse::<f64>().map(|value| json!(value)).map_err(|_| {
        Failure::usage(format!(
            "invalid value for temperature: {raw:?} is not a number"
        ))
    })
}

fn run(app: &App, argv: &[&str]) -> narthex::Report {
    let out = BufferSink::new();
    let err = BufferSink::new();
    let host = Native::new(app, &out, &err);
    let argv: Vec<String> = argv.iter().map(|word| (*word).to_string()).collect();
    let report = run_with(
        &host,
        &Line {
            argv: &argv,
            env: &HashMap::new(),
        },
    );
    assert_eq!(i64::from(report.exit_code), 0, "{}", err.text());
    report
}

#[test]
fn a_type_converter_feeds_the_handlers_from_value() {
    let app = App::builder("demo")
        .converter(Temperature::NAME, temperature)
        .command(
            Command::new("show")
                .param(
                    Param::option("temperature")
                        .r#type(Temperature::NAME)
                        .required(true),
                )
                .handler("demo", "show", |args| async move {
                    let value = arg::<Temperature>(&args, "temperature")?;
                    Ok(json!(value.0))
                }),
        )
        .build();

    assert_eq!(
        run(&app, &["show", "--temperature", "21.5"]).records,
        [json!(21.5)]
    );
}

#[test]
fn optional_and_repeated_inputs_use_the_item_annotation() {
    let app = App::builder("demo")
        .converter(Temperature::NAME, temperature)
        .command(
            Command::new("show")
                .param(
                    Param::option("temperature")
                        .r#type("Temperature | None")
                        .required(true),
                )
                .param(
                    Param::option("readings")
                        .r#type("list[Temperature]")
                        .required(true),
                )
                .handler("demo", "show", |args| async move {
                    let value = arg::<Option<Temperature>>(&args, "temperature")?.unwrap();
                    let readings = arg::<Vec<Temperature>>(&args, "readings")?;
                    Ok(json!([
                        value.0,
                        readings.iter().map(|item| item.0).collect::<Vec<_>>()
                    ]))
                }),
        )
        .build();

    let report = run(
        &app,
        &[
            "show",
            "--temperature",
            "20",
            "--readings",
            "21",
            "--readings",
            "22.5",
        ],
    );
    assert_eq!(report.records, [json!([20.0, [21.0, 22.5]])]);
}

#[test]
fn an_optional_repeated_item_uses_the_item_annotation() {
    let app = App::builder("demo")
        .converter(Temperature::NAME, temperature)
        .command(
            Command::new("show")
                .param(Param::option("readings").r#type("list[Temperature] | None"))
                .handler("demo", "show", |_| async { Ok(Value::Null) }),
        )
        .build();
    let input = &app.document().node.full.as_ref().unwrap().commands[0]
        .command
        .params[0];
    let path = vec!["demo".to_string(), "show".to_string()];

    assert_eq!(
        app.convert(&path, input, "23", "--readings", true).unwrap(),
        json!(23.0)
    );
}

#[test]
fn an_optional_repeated_input_converts_every_token_through_native() {
    let app = App::builder("demo")
        .converter(Temperature::NAME, temperature)
        .command(
            Command::new("show")
                .param(
                    Param::option("readings")
                        .r#type("list[Temperature] | None")
                        .required(true),
                )
                .handler("demo", "show", |args| async move {
                    let readings = arg::<Option<Vec<Temperature>>>(&args, "readings")?.unwrap();
                    Ok(json!(
                        readings.iter().map(|item| item.0).collect::<Vec<_>>()
                    ))
                }),
        )
        .build();

    let report = run(&app, &["show", "--readings", "23", "--readings", "24.5"]);
    assert_eq!(report.records, [json!([23.0, 24.5])]);
}

#[test]
fn an_input_converter_overrides_the_type_converter() {
    let app = App::builder("demo")
        .converter(Temperature::NAME, |_| Ok(json!(0.0)))
        .command(
            Command::new("show")
                .param(
                    Param::option("temperature")
                        .r#type(Temperature::NAME)
                        .required(true)
                        .convert(|raw| {
                            raw.strip_suffix('C')
                                .unwrap_or(raw)
                                .parse::<f64>()
                                .map(|value| json!(value))
                                .map_err(|_| Failure::usage("expected a Celsius temperature"))
                        }),
                )
                .handler("demo", "show", |args| async move {
                    Ok(args.get("temperature").cloned().unwrap_or(Value::Null))
                }),
        )
        .build();

    assert_eq!(
        run(&app, &["show", "--temperature", "21C"]).records,
        [json!(21.0)]
    );
}

#[test]
fn an_input_converter_is_indexed_by_its_mounted_command_path() {
    let child = App::group("admin").command(
        Command::new("show")
            .param(
                Param::argument("temperature")
                    .r#type(Temperature::NAME)
                    .convert(|raw| {
                        raw.strip_suffix('C')
                            .unwrap_or(raw)
                            .parse::<f64>()
                            .map(|value| json!(value))
                            .map_err(|_| Failure::usage("expected a Celsius temperature"))
                    }),
            )
            .handler("demo", "admin_show", |args| async move {
                Ok(args.get("temperature").cloned().unwrap_or(Value::Null))
            }),
    );
    let app = App::builder("demo").include(child).build();

    assert_eq!(run(&app, &["admin", "show", "21C"]).records, [json!(21.0)]);
}

#[test]
fn registration_does_not_change_the_ir() {
    let command = || {
        Command::new("show")
            .param(Param::option("temperature").r#type(Temperature::NAME))
            .handler("demo", "show", |_| async { Ok(Value::Null) })
    };
    let plain = App::builder("demo").command(command()).build();
    let converted = App::builder("demo")
        .converter(Temperature::NAME, temperature)
        .command(command())
        .build();

    assert_eq!(plain.document().to_value(), converted.document().to_value());
}
