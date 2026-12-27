//! The example's own tests: what a reader of this directory would write
//! first, run against the binary the way its README runs it.
//!
//! They are the Rust half of `examples/invoice-py/tests/test_invoice.py`:
//! the same claims, made through `invoice` and a scratch directory instead
//! of through the app in-process. The differential harness
//! (`conformance/invoices`) is what compares the two apps byte for byte;
//! these are what a reader checks before believing the harness.

use std::path::{Path, PathBuf};
use std::process::Command;

/// The command's own binary, as Cargo builds it for this test.
const INVOICE: &str = env!("CARGO_BIN_EXE_invoice");

/// One scratch directory of its own: a ledger no other test can see.
fn scratch(name: &str) -> PathBuf {
    let path = std::env::temp_dir().join(format!("invoice-rs-{name}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&path);
    std::fs::create_dir_all(&path).expect("a scratch directory");
    path
}

/// One `invoice` line, run in `dir` with that directory's own ledger.
///
/// `INVOICE_FILE` is set rather than left to the default so a test never
/// depends on where the process happens to start.
fn invoice(dir: &Path, argv: &[&str]) -> std::process::Output {
    Command::new(INVOICE)
        .args(argv)
        .current_dir(dir)
        .env("INVOICE_FILE", dir.join("invoices.json"))
        .output()
        .expect("the example binary runs")
}

/// A run's stdout, which every test here reads as text.
fn out(output: &std::process::Output) -> String {
    String::from_utf8(output.stdout.clone()).expect("stdout is text")
}

/// A run's stderr, which every test here reads as text.
fn err(output: &std::process::Output) -> String {
    String::from_utf8(output.stderr.clone()).expect("stderr is text")
}

#[test]
fn a_new_invoice_is_open_and_numbered_from_one() {
    let dir = scratch("new");
    let added = invoice(&dir, &["--json", "new", "Ada", "1200"]);
    assert!(added.status.success(), "{}", err(&added));
    // a handler returns the Invoice it made; --json is how a program reads it
    assert_eq!(
        out(&added),
        "{\"id\":1,\"customer\":\"Ada\",\"amount\":1200.0,\"state\":\"open\"}\n"
    );
}

#[test]
fn the_ledger_is_a_file_that_stays_written() {
    let dir = scratch("ledger");
    assert!(invoice(&dir, &["--json", "new", "Ada", "1200"]).status.success());
    let text = std::fs::read_to_string(dir.join("invoices.json")).expect("the ledger is written");
    // the file the Python twin would have written: two-space indent, one
    // trailing newline, fields in declaration order
    assert_eq!(
        text,
        "[\n  {\n    \"id\": 1,\n    \"customer\": \"Ada\",\n    \"amount\": 1200.0,\n    \"state\": \"open\"\n  }\n]\n"
    );
}

#[test]
fn report_is_tsv_on_a_pipe() {
    let dir = scratch("report");
    assert!(invoice(&dir, &["--json", "new", "Ada", "1200"]).status.success());
    assert!(
        invoice(&dir, &["--json", "new", "Grace", "300.5"])
            .status
            .success()
    );
    let report = invoice(&dir, &["report"]);
    assert!(report.status.success(), "{}", err(&report));
    assert_eq!(
        out(&report),
        "customer\tcount\tamount\nAda\t1\t1200.0\nGrace\t1\t300.5\n"
    );
}

#[test]
fn a_move_backwards_is_refused_and_the_run_exits_5() {
    let dir = scratch("conflict");
    assert!(invoice(&dir, &["--json", "new", "Ada", "1200"]).status.success());
    assert!(invoice(&dir, &["--json", "pay", "1"]).status.success());
    let again = invoice(&dir, &["pay", "1"]);
    assert_eq!(again.status.code(), Some(5));
    let text = err(&again);
    assert!(text.contains("invoice 1 is paid and cannot move to paid"), "{text}");
    assert!(text.contains("hint: it is already paid"), "{text}");
}

#[test]
fn a_missing_invoice_is_a_not_found_and_the_run_exits_4() {
    let dir = scratch("not-found");
    let missing = invoice(&dir, &["show", "99"]);
    assert_eq!(missing.status.code(), Some(4));
    let text = err(&missing);
    assert!(text.contains("there is no invoice 99"), "{text}");
}

#[test]
fn the_token_never_reaches_the_output() {
    let dir = scratch("whoami");
    let asked = invoice(&dir, &["whoami", "--token", "CANARY-please"]);
    assert!(asked.status.success(), "{}", err(&asked));
    assert_eq!(out(&asked), "user\tdemo\ntoken_length\t13\n");
    assert!(!out(&asked).contains("CANARY"), "the secret reached stdout");
    assert!(!err(&asked).contains("CANARY"), "the secret reached stderr");
}

#[test]
fn a_missing_token_is_a_usage_error_and_the_run_exits_2() {
    let dir = scratch("no-token");
    let asked = invoice(&dir, &["whoami"]);
    assert_eq!(asked.status.code(), Some(2));
    assert!(err(&asked).contains("missing --token"), "{}", err(&asked));
}

#[test]
fn an_empty_ledger_counts_nothing_as_an_integer() {
    // Python's `sum([])` is the integer 0 and prints `0`, not `0.0`; the record
    // is the framework's to write, so the two apps have to agree on the spelling.
    let dir = scratch("empty-total");
    let total = invoice(&dir, &["total"]);
    assert!(total.status.success(), "{}", err(&total));
    assert_eq!(
        out(&total),
        "invoices\t0\ntotal_draft\t0\ntotal_open\t0\ntotal_paid\t0\n"
    );
    let json = invoice(&dir, &["--json", "total"]);
    assert_eq!(
        out(&json),
        "{\"invoices\":0,\"total_draft\":0,\"total_open\":0,\"total_paid\":0}\n"
    );
}

#[test]
fn the_ledger_is_the_file_the_other_app_writes() {
    // `examples/invoice-py` asserts these same bytes; the harness compares the
    // two ledgers as one of its channels.
    let dir = scratch("ledger-shape");
    assert!(invoice(&dir, &["--json", "new", "Ada", "1200"]).status.success());
    let text = std::fs::read_to_string(dir.join("invoices.json")).expect("the ledger is written");
    assert_eq!(
        text,
        "[\n  {\n    \"id\": 1,\n    \"customer\": \"Ada\",\n    \"amount\": 1200.0,\n    \"state\": \"open\"\n  }\n]\n"
    );
}
