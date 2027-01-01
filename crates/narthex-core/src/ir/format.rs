//! The canonical float formatters of decision-10.
//!
//! * Floats are the shortest round-trip text, in exponent form when the
//!   decimal exponent is below −4 or 16 and above -- Python's ``str`` of a
//!   float, which is also what ``json.dumps`` writes.
//!
//! These live in `ir`, the lowest-level module, so that the error `repr`
//! (`ir::error`) and the renderer (`render::format`) share one implementation
//! and cannot drift apart. The renderer re-exports them from here.

/// A float as the reference writes it: ``str`` of a Python float, which is
/// the shortest text that reads back as the same value, in exponent form
/// when the decimal exponent is below −4 or 16 and above.
pub fn float_text(value: f64) -> String {
    if value.is_nan() {
        return "nan".to_string();
    }
    if value.is_infinite() {
        return (if value > 0.0 { "inf" } else { "-inf" }).to_string();
    }
    let negative = value.is_sign_negative();
    let scientific = format!("{:e}", value.abs());
    let (mantissa, exponent) = scientific.split_once('e').expect("Rust writes an exponent");
    let exponent: i32 = exponent.parse().expect("a decimal exponent");
    let (head, tail) = match mantissa.split_once('.') {
        Some((head, tail)) => (head, tail),
        None => (mantissa, ""),
    };
    let digits = format!("{head}{tail}");
    let text = if (-4..16).contains(&exponent) {
        if exponent >= 0 {
            let cut = exponent as usize + 1;
            if digits.len() >= cut {
                let (whole, fraction) = digits.split_at(cut);
                if fraction.is_empty() {
                    format!("{whole}.0")
                } else {
                    format!("{whole}.{fraction}")
                }
            } else {
                format!("{digits}{}.0", "0".repeat(cut - digits.len()))
            }
        } else {
            format!(
                "0.{}{digits}",
                "0".repeat(exponent.unsigned_abs() as usize - 1)
            )
        }
    } else {
        let (head, tail) = digits.split_at(1);
        let mantissa = if tail.is_empty() {
            head.to_string()
        } else {
            format!("{head}.{tail}")
        };
        let exponent = if exponent < 0 {
            format!("-{:02}", exponent.unsigned_abs())
        } else {
            format!("+{exponent:02}")
        };
        format!("{mantissa}e{exponent}")
    };
    if negative { format!("-{text}") } else { text }
}

/// A float as one JSON document writes it: the same text, and a refusal for
/// the numbers JSON has none (Python's ``real_json``).
pub fn float_json(value: f64) -> Result<String, String> {
    if !value.is_finite() {
        return Err(format!(
            "cannot encode {} at $: JSON has no such number",
            float_text(value)
        ));
    }
    Ok(float_text(value))
}
