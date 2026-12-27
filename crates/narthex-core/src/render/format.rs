//! The canonical formatters of decision-10: floats, moments, durations and
//! display width, with the bytes both implementations must agree on (task-33).
//!
//! * Floats are the shortest round-trip text, in exponent form when the
//!   decimal exponent is below −4 or 16 and above -- Python's ``str`` of a
//!   float, which is also what ``json.dumps`` writes.
//! * Moments are RFC 3339, with ``Z`` for UTC: the raw ISO text the tag
//!   carried, its UTC offset spelled the one way the decision names.
//! * Durations are Go's own algorithm (golang/go ``Duration.String``),
//!   nanoseconds as Go holds them: ``1h30m0s`` for 5400 seconds.
//! * Display width is one shared fixture: the cell table Rich measures with
//!   (Unicode 17.0.0, ambiguous width 1), binary-searched per character.

use super::width_table::WIDTHS;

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

/// A moment as the reference writes it: the ISO text it carried, with the
/// UTC offset spelled ``Z`` (decision-10).
pub fn moment_text(raw: &str) -> String {
    match raw.strip_suffix("+00:00") {
        Some(stem) => format!("{stem}Z"),
        None => raw.to_string(),
    }
}

/// A duration in nanoseconds as Go writes it: the algorithm of
/// golang/go's ``Duration.String``, units h, m, s, ms, µs, ns.
pub fn duration_text(nanoseconds: i64) -> String {
    let negative = nanoseconds < 0;
    let mut units = nanoseconds.unsigned_abs();
    let text = if units < 1_000_000_000 {
        // Smaller units, with the fraction's trailing zeros gone.
        if units == 0 {
            "0s".to_string()
        } else if units < 1_000 {
            format!("{units}ns")
        } else if units < 1_000_000 {
            format!("{}{}µs", fraction(units, 3), units / 1_000)
        } else {
            format!("{}{}ms", fraction(units, 6), units / 1_000_000)
        }
    } else {
        let seconds = units / 1_000_000_000;
        units %= 1_000_000_000;
        let mut text = format!("{}{}s", fraction(units, 9), seconds % 60);
        let minutes = seconds / 60;
        if minutes > 0 {
            text = format!("{}m{text}", minutes % 60);
            let hours = minutes / 60;
            if hours > 0 {
                text = format!("{hours}h{text}");
            }
        }
        text
    };
    if negative { format!("-{text}") } else { text }
}

/// Go's ``fmtFrac``: the fraction of ``value / 10**precision``, with the
/// trailing zeros and the decimal point dropped when there is nothing after
/// it.
fn fraction(value: u64, precision: u32) -> String {
    let mut digits: Vec<u8> = Vec::new();
    let mut printing = false;
    let mut rest = value;
    for _ in 0..precision {
        let digit = rest % 10;
        printing = printing || digit != 0;
        if printing {
            digits.push(b'0' + digit as u8);
        }
        rest /= 10;
    }
    if digits.is_empty() {
        return String::new();
    }
    digits.reverse();
    format!(".{}", String::from_utf8(digits).expect("decimal digits"))
}

/// The cells one line of text occupies: Rich's table, summed per character
/// (decision-10's shared fixture, ambiguous width 1).
pub fn display_width(text: &str) -> usize {
    text.chars().map(cell_size).sum()
}

/// The cells one character occupies: zero for the controls Rich counts as
/// none, two where the table says wide, one everywhere else.
fn cell_size(character: char) -> usize {
    let codepoint = character as u32;
    if (codepoint != 0 && codepoint < 32) || (0x7F..0xA0).contains(&codepoint) {
        return 0;
    }
    let mut low = 0usize;
    let mut high = WIDTHS.len();
    while low < high {
        let middle = (low + high) / 2;
        let (start, end, width) = WIDTHS[middle];
        if codepoint < start {
            high = middle;
        } else if codepoint > end {
            low = middle + 1;
        } else {
            return width as usize;
        }
    }
    1
}
