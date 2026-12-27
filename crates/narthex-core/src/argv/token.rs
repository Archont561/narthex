//! The tokenizer's own rules: what a token is, and how it splits at the first `=`.

/// True for a token that is an option word: it starts with a dash and is not
/// a negative number (doc-18 §4).
///
/// The negative-number test is the Python reference's `-.?\\d` at the start
/// of the token -- a dash, an optional dot, a digit -- so `-5` and `-.5` are
/// values while `-x`, `--5` and `--` are options. The digit test is ASCII:
/// Python's `\\d` would read any Unicode decimal digit, which a command line
/// has no business hiding a flag behind.
pub fn is_option(token: &str) -> bool {
    let bytes = token.as_bytes();
    if bytes.first() != Some(&b'-') {
        return false;
    }
    // `-.?\d`: the dash, then optionally a dot, then a digit -- a value.
    let negative = match bytes.get(1) {
        Some(b'.') => bytes.get(2).is_some_and(|digit| digit.is_ascii_digit()),
        Some(digit) => digit.is_ascii_digit(),
        None => false,
    };
    !negative
}

/// The token split at its first `=`: the name, whether there was an equals,
/// and what stood after it. `--x=1` is `("--x", true, "1")`; `--x` is
/// `("--x", false, "")`.
pub fn partition(token: &str) -> (&str, bool, &str) {
    match token.find('=') {
        Some(at) => (&token[..at], true, &token[at + 1..]),
        None => (token, false, ""),
    }
}

#[cfg(test)]
mod tests {
    use super::{is_option, partition};

    #[test]
    fn negative_numbers_are_values() {
        assert!(!is_option("-5"));
        assert!(!is_option("-.5"));
        assert!(!is_option("-3.0e9"));
        assert!(is_option("-x"));
        assert!(is_option("--5"));
        assert!(is_option("--"));
        assert!(is_option("-"));
        assert!(is_option("--.x"));
        assert!(!is_option("a"));
    }

    #[test]
    fn splits_at_the_first_equals_only() {
        assert_eq!(partition("--times=3"), ("--times", true, "3"));
        assert_eq!(
            partition("--name=value=more"),
            ("--name", true, "value=more")
        );
        assert_eq!(partition("--times"), ("--times", false, ""));
        assert_eq!(partition("--="), ("--", true, ""));
    }
}
