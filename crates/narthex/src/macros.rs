//! Declarative sugar over the facade's real APIs (task-69).
//!
//! These are `macro_rules!` macros, not signature-reading proc macros. The
//! procedural `#[app]` / `#[commands]` family remains in `narthex-macros`.
//! Every expansion here is a thin call into [`App`], [`Command`], [`Param`],
//! [`Failure`], or [`run_with`](crate::run_with), so the same behavior is
//! available without macros.
//!
//! The declaration forms are deliberately small:
//!
//! - `option!("name")` and `argument!("name")` construct [`Param`] values;
//!   named one-argument builder settings and a positional type are accepted.
//! - `command!("name")` constructs a [`Command`]. Named one-argument builder
//!   settings are accepted, as are the explicit handler forms shown below.
//! - `ir!(value)` turns an [`App`], [`Builder`], [`Command`], [`Param`], or
//!   existing IR value into contract-1 JSON. A literal object is also
//!   accepted and receives the current IR version marker when none is spelled.
//! - `assert_run!(app, argv, env, code, records, out, err)` runs the same
//!   [`run_with`](crate::run_with) seam and asserts all four outcomes. The
//!   two- and three-argument forms return `(code, records, out, err)` instead.

use narthex_core::ir::model::Document;
use narthex_core::serde_json::Value;

use crate::app::{command_ir_ref, param_ir};
use crate::{App, Builder, Command, Param};

/// Conversion into the contract-1 JSON used by [`ir!`].
///
/// This is public because exported macros are expanded in the caller's crate;
/// authors normally call [`ir!`] rather than naming the trait themselves.
pub trait IntoIr {
    /// Convert this declaration or value into its contract-1 JSON shape.
    fn into_ir(self) -> Value;
}

impl IntoIr for App {
    fn into_ir(self) -> Value {
        self.document().to_value()
    }
}

impl IntoIr for &App {
    fn into_ir(self) -> Value {
        self.document().to_value()
    }
}

impl IntoIr for Builder {
    fn into_ir(self) -> Value {
        self.build().into_ir()
    }
}

impl IntoIr for Param {
    fn into_ir(self) -> Value {
        param_ir(self)
    }
}

impl IntoIr for &Param {
    fn into_ir(self) -> Value {
        param_ir(self.clone())
    }
}

impl IntoIr for Command {
    fn into_ir(self) -> Value {
        command_ir_ref(&self)
    }
}

impl IntoIr for &Command {
    fn into_ir(self) -> Value {
        command_ir_ref(self)
    }
}

impl IntoIr for Document {
    fn into_ir(self) -> Value {
        self.to_value()
    }
}

impl IntoIr for &Document {
    fn into_ir(self) -> Value {
        self.to_value()
    }
}

impl IntoIr for Value {
    fn into_ir(self) -> Value {
        self
    }
}

impl IntoIr for &Value {
    fn into_ir(self) -> Value {
        self.clone()
    }
}

/// Declare the process entry for an [`Application`](crate::Application).
///
/// This spells `narthex::run::<App>()`: the generated `main` returns the
/// [`ExitCode`](std::process::ExitCode) from that real runner.
///
/// ```no_run
/// struct Demo;
/// impl narthex::Application for Demo {
///     fn app() -> narthex::App {
///         narthex::App::builder("demo").build()
///     }
/// }
/// narthex::cli_main!(Demo);
/// ```
#[cfg(feature = "cli")]
#[macro_export]
macro_rules! cli_main {
    ($app:ty) => {
        fn main() -> ::std::process::ExitCode {
            $crate::run::<$app>()
        }
    };
}

/// Construct a usage failure (decision-7 exit code 2).
///
/// This spells [`Failure::usage`](crate::failures::Failure::usage), so the
/// framework-owned kind and status cannot be supplied by the caller.
///
/// A literal is formatted like `format!`; a non-literal expression is passed
/// directly to [`Failure::usage`](crate::failures::Failure::usage).
#[macro_export]
macro_rules! usage_error {
    ($fmt:literal) => {
        $crate::failures::Failure::usage(::std::format!($fmt))
    };
    ($fmt:literal, $($args:tt)*) => {
        $crate::failures::Failure::usage(::std::format!($fmt, $($args)*))
    };
    ($message:expr) => {
        $crate::failures::Failure::usage($message)
    };
}

/// Construct a policy refusal (decision-7 exit code 3).
///
/// This spells [`Failure::refused`](crate::failures::Failure::refused).
#[macro_export]
macro_rules! refused {
    ($fmt:literal) => {
        $crate::failures::Failure::refused(::std::format!($fmt))
    };
    ($fmt:literal, $($args:tt)*) => {
        $crate::failures::Failure::refused(::std::format!($fmt, $($args)*))
    };
    ($message:expr) => {
        $crate::failures::Failure::refused($message)
    };
}

/// Construct a not-found failure (decision-7 exit code 4).
///
/// This spells [`Failure::not_found`](crate::failures::Failure::not_found).
#[macro_export]
macro_rules! not_found {
    ($fmt:literal) => {
        $crate::failures::Failure::not_found(::std::format!($fmt))
    };
    ($fmt:literal, $($args:tt)*) => {
        $crate::failures::Failure::not_found(::std::format!($fmt, $($args)*))
    };
    ($message:expr) => {
        $crate::failures::Failure::not_found($message)
    };
}

/// Construct a conflict failure (decision-7 exit code 5).
///
/// This spells [`Failure::conflict`](crate::failures::Failure::conflict).
#[macro_export]
macro_rules! conflict {
    ($fmt:literal) => {
        $crate::failures::Failure::conflict(::std::format!($fmt))
    };
    ($fmt:literal, $($args:tt)*) => {
        $crate::failures::Failure::conflict(::std::format!($fmt, $($args)*))
    };
    ($message:expr) => {
        $crate::failures::Failure::conflict($message)
    };
}

/// Construct an [`Param::option`] declaration.
///
/// Every form is a spelling over `Param::option` followed by its real builder
/// methods; no declaration data is reimplemented here.
///
/// Named settings use the builder's method names, for example
/// `option!("limit", r#type = "int", default = 20)` (or `type = "int"`).
/// The positional forms `option!("name", type)`, `option!("name", type, default)`, and
/// `option!("name", type, default, help)` are shorthands for the same chain.
#[macro_export]
macro_rules! option {
    ($name:expr, secret = true) => {
        $crate::Param::option($name).secret()
    };
    ($name:expr, secret = false) => {
        $crate::Param::option($name)
    };
    ($name:expr, variadic = true) => {
        $crate::Param::option($name).variadic()
    };
    ($name:expr, variadic = false) => {
        $crate::Param::option($name)
    };
    ($name:expr, type = $ty:expr) => {
        $crate::Param::option($name).r#type($ty)
    };
    ($name:expr, type = $ty:expr, $($key:ident = $value:expr),+ $(,)?) => {{
        let param = $crate::Param::option($name).r#type($ty);
        $(let param = param.$key($value);)+
        param
    }};
    ($name:expr, $($key:ident = $value:expr),+ $(,)?) => {{
        let param = $crate::Param::option($name);
        $(let param = param.$key($value);)+
        param
    }};
    ($name:expr, $ty:expr) => {
        $crate::Param::option($name).r#type($ty)
    };
    ($name:expr, $ty:expr, $default:expr) => {
        $crate::Param::option($name).r#type($ty).default($default)
    };
    ($name:expr, $ty:expr, $default:expr, $help:expr) => {
        $crate::Param::option($name)
            .r#type($ty)
            .default($default)
            .help($help)
    };
    ($name:expr) => {
        $crate::Param::option($name)
    };
}

/// Construct an [`Param::argument`] declaration.
///
/// This spells `Param::argument` and its builder methods. The accepted
/// settings are the positional counterpart of [`option!`].
#[macro_export]
macro_rules! argument {
    ($name:expr, secret = true) => {
        $crate::Param::argument($name).secret()
    };
    ($name:expr, secret = false) => {
        $crate::Param::argument($name)
    };
    ($name:expr, variadic = true) => {
        $crate::Param::argument($name).variadic()
    };
    ($name:expr, variadic = false) => {
        $crate::Param::argument($name)
    };
    ($name:expr, type = $ty:expr) => {
        $crate::Param::argument($name).r#type($ty)
    };
    ($name:expr, type = $ty:expr, $($key:ident = $value:expr),+ $(,)?) => {{
        let param = $crate::Param::argument($name).r#type($ty);
        $(let param = param.$key($value);)+
        param
    }};
    ($name:expr, $($key:ident = $value:expr),+ $(,)?) => {{
        let param = $crate::Param::argument($name);
        $(let param = param.$key($value);)+
        param
    }};
    ($name:expr, $ty:expr) => {
        $crate::Param::argument($name).r#type($ty)
    };
    ($name:expr, $ty:expr, $default:expr) => {
        $crate::Param::argument($name).r#type($ty).default($default)
    };
    ($name:expr, $ty:expr, $default:expr, $help:expr) => {
        $crate::Param::argument($name)
            .r#type($ty)
            .default($default)
            .help($help)
    };
    ($name:expr) => {
        $crate::Param::argument($name)
    };
}

/// Construct a [`Command`] declaration (temporary builder staging).
///
/// TASK-36's signature-reading attribute macros are already present; this
/// declarative spelling is temporary until that path supersedes it. Every form
/// expands to `Command::new` followed by the corresponding builder calls.
///
/// Named one-argument builder settings are accepted. The explicit handler
/// forms are `command!(name, module, qualname, body)` and
/// `command!(name, summary, module, qualname, body)`. For a short handler,
/// `command!(name, handler = body)` files it under `module_path!()` and the
/// command name. Advanced chains can always be written on the returned
/// [`Command`] directly.
#[macro_export]
macro_rules! command {
    ($name:expr, handler = ($module:expr, $qualname:expr, $body:expr)) => {
        $crate::Command::new($name).handler($module, $qualname, $body)
    };
    ($name:expr, handler = $body:expr) => {{
        let name = $name.to_string();
        let qualname = name.clone();
        $crate::Command::new(name).handler(module_path!(), &qualname, $body)
    }};
    ($name:expr, returns = ($ty:expr, $qualnames:expr)) => {
        $crate::Command::new($name).returns($ty, $qualnames)
    };
    ($name:expr, returns = $ty:expr) => {
        $crate::Command::new($name).returns($ty, &[])
    };
    ($name:expr, builtin = true) => {
        $crate::Command::new($name).builtin()
    };
    ($name:expr, builtin = false) => {
        $crate::Command::new($name)
    };
    ($name:expr, context = true) => {
        $crate::Command::new($name).context()
    };
    ($name:expr, context = false) => {
        $crate::Command::new($name)
    };
    ($name:expr, $($key:ident = $value:expr),+ $(,)?) => {{
        let command = $crate::Command::new($name);
        $(let command = command.$key($value);)+
        command
    }};
    ($name:expr, $module:expr, $qualname:expr, $body:expr) => {
        $crate::Command::new($name).handler($module, $qualname, $body)
    };
    ($name:expr, $summary:expr, $module:expr, $qualname:expr, $body:expr) => {
        $crate::Command::new($name)
            .summary($summary)
            .handler($module, $qualname, $body)
    };
    ($name:expr, $summary:expr, $description:expr) => {
        $crate::Command::new($name)
            .summary($summary)
            .description($description)
    };
    ($name:expr, $summary:expr) => {
        $crate::Command::new($name).summary($summary)
    };
    ($name:expr) => {
        $crate::Command::new($name)
    };
}

/// Emit contract-1 JSON from a declaration or a literal object.
///
/// Builder values use [`IntoIr`], so their output is the same ordered data as
/// the corresponding builder document. A literal object receives the current
/// `IR_VERSION` marker when it does not spell one; explicit literal data is
/// otherwise preserved for the strict reader to validate.
#[macro_export]
macro_rules! ir {
    ({ $($tokens:tt)* }) => {
        $crate::serde_json::json!({
            "ir": $crate::ir::model::IR_VERSION,
            $($tokens)*
        })
    };
    ($value:expr) => {
        $crate::IntoIr::into_ir($value)
    };
}

/// Run an app through [`run_with`](crate::run_with) and assert its complete
/// outcome.
///
/// The seven-argument form takes an explicit environment; the six-argument
/// form uses an empty environment. With only `app`, `argv`, and optionally
/// `env`, the macro instead returns `(code, records, out, err)` for custom
/// assertions.
#[cfg(feature = "cli")]
#[macro_export]
macro_rules! assert_run {
    (@run $app:expr, $argv:expr, $env:expr) => {{
        let app = $app;
        let argv: ::std::vec::Vec<String> = $argv
            .into_iter()
            .map(|argument| argument.to_string())
            .collect();
        let env = $env;
        let out = $crate::host::BufferSink::new();
        let err = $crate::host::BufferSink::new();
        let host = $crate::Native::new(&app, &out, &err);
        let report = $crate::run_with(
            &host,
            &$crate::Line {
                argv: &argv,
                env: &env,
            },
        );
        (report.exit_code, report.records, out.text(), err.text())
    }};
    ($app:expr, $argv:expr, $env:expr, $code:expr, $records:expr, $out:expr, $err:expr) => {{
        let (code, records, out, err) = $crate::assert_run!(@run $app, $argv, $env);
        ::std::assert_eq!(code, $code);
        ::std::assert_eq!(records, $records);
        ::std::assert_eq!(out, $out);
        ::std::assert_eq!(err, $err);
    }};
    ($app:expr, $argv:expr, $code:expr, $records:expr, $out:expr, $err:expr) => {{
        let (code, records, out, err) = $crate::assert_run!(
            @run
            $app,
            $argv,
            ::std::collections::HashMap::new()
        );
        ::std::assert_eq!(code, $code);
        ::std::assert_eq!(records, $records);
        ::std::assert_eq!(out, $out);
        ::std::assert_eq!(err, $err);
    }};
    ($app:expr, $argv:expr, $env:expr) => {
        $crate::assert_run!(@run $app, $argv, $env)
    };
    ($app:expr, $argv:expr) => {
        $crate::assert_run!(
            @run
            $app,
            $argv,
            ::std::collections::HashMap::new()
        )
    };
}
