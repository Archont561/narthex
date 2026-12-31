//! The schema seam the macros need (task-36): the name a custom type is
//! spelled with in the IR, and the conversion from the args map's value
//! to the parameter's Rust type.
//!
//! [`Schema`] and [`FromValue`] are implemented here for the built-ins a
//! signature can carry; `#[derive(Schema)]` (in `narthex-macros`) writes
//! both for an author's own type, so a custom parameter reads as far as
//! a built-in does (AC#4).

use narthex_core::failures::Failure;
use narthex_core::serde_json::{Map, Value};

/// What a custom type tells the macros: the name its inputs are spelled
/// with in the IR. The `Schema` derive implements it — and the
/// [`FromValue`] the handler-side extraction needs — beside it.
pub trait Schema {
    /// The type's name as the IR spells it.
    const NAME: &'static str;
}

/// A parameter's Rust type, read from the args map the pipeline built:
/// the handler-side inverse of the binder's conversion. The macros'
/// expansion calls [`arg`] for every marked parameter; a mismatch is a
/// [`Failure`] naming what was expected and what arrived.
pub trait FromValue: Sized {
    /// The value as this type, or the failure the mismatch names.
    fn from_value(value: &Value) -> Result<Self, Failure>;
}

/// One parameter out of the args map: what the macros' expansion calls
/// for every `#[option]` / `#[argument]`. A key the run did not carry
/// reads as `null`, so an `Option` parameter is `None` and a required
/// one fails with the name it missed.
pub fn arg<T: FromValue>(args: &Map<String, Value>, name: &str) -> Result<T, Failure> {
    match args.get(name) {
        Some(value) => T::from_value(value),
        None => T::from_value(&Value::Null),
    }
    .map_err(|failure| Failure::internal(format!("{name}: {}", failure.text_error())))
}

/// The failure a value of the wrong shape produces, worded the way the
/// binder's refusals are: what was expected, and what arrived.
fn mismatch(expected: &str, value: &Value) -> Failure {
    Failure::internal(format!("expected {expected}, found {value}"))
}

impl FromValue for String {
    fn from_value(value: &Value) -> Result<Self, Failure> {
        match value {
            Value::String(text) => Ok(text.clone()),
            other => Err(mismatch("str", other)),
        }
    }
}

/// A provider can yield a filesystem path as its JSON string value. Command
/// dependencies use the same `FromValue` extraction as CLI inputs, but their
/// key is the provider's `module:qualname` rather than a parameter name.
impl FromValue for std::path::PathBuf {
    fn from_value(value: &Value) -> Result<Self, Failure> {
        String::from_value(value).map(std::path::PathBuf::from)
    }
}

impl FromValue for bool {
    fn from_value(value: &Value) -> Result<Self, Failure> {
        match value {
            Value::Bool(flag) => Ok(*flag),
            other => Err(mismatch("bool", other)),
        }
    }
}

impl FromValue for f64 {
    fn from_value(value: &Value) -> Result<Self, Failure> {
        value.as_f64().ok_or_else(|| mismatch("float", value))
    }
}

/// The integer conversions: the binder's `int` arrives as a JSON number
/// that must fit the parameter's own width.
macro_rules! unsigned_integers {
    ($($ty:ty),* $(,)?) => {
        $(
            impl FromValue for $ty {
                fn from_value(value: &Value) -> Result<Self, Failure> {
                    value
                        .as_u64()
                        .and_then(|number| <$ty>::try_from(number).ok())
                        .ok_or_else(|| mismatch("int", value))
                }
            }
        )*
    };
}

macro_rules! signed_integers {
    ($($ty:ty),* $(,)?) => {
        $(
            impl FromValue for $ty {
                fn from_value(value: &Value) -> Result<Self, Failure> {
                    value
                        .as_i64()
                        .and_then(|number| <$ty>::try_from(number).ok())
                        .ok_or_else(|| mismatch("int", value))
                }
            }
        )*
    };
}

unsigned_integers!(u8, u16, u32, u64, usize);
signed_integers!(i8, i16, i32, i64, isize);

impl<T: FromValue> FromValue for Option<T> {
    fn from_value(value: &Value) -> Result<Self, Failure> {
        match value {
            Value::Null => Ok(None),
            other => T::from_value(other).map(Some),
        }
    }
}

impl<T: FromValue> FromValue for Vec<T> {
    fn from_value(value: &Value) -> Result<Self, Failure> {
        match value {
            Value::Array(items) => items.iter().map(T::from_value).collect(),
            other => Err(mismatch("list", other)),
        }
    }
}
