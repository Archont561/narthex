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

// The canonical float formatters of decision-10 live in `ir` (the lowest-level
// module) so that the error `repr` (`ir::error`) and the renderer share one
// implementation and cannot drift apart. They are re-exported here so the
// renderer's callers (`value.rs`, `json.rs`) keep using `format::` unchanged.
pub use crate::ir::format::{float_json, float_text};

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
