//! The example's own tests: what a reader of this directory would write
//! first, run against the binary the way its README runs it.
//!
//! They are the Rust half of `examples/invoice-py/tests/test_invoice.py`:
//! the same claims, made through `invoice` and a scratch directory instead
//! of through the app in-process. The differential harness
//! (`conformance/invoices`) is what compares the two apps byte for byte;
//! these are what a reader checks before believing the harness.

use std::path::{Path, PathBuf};
use std::process::{Command, Output};

use invoice_rs::Invoices;
use narthex::Application;

/// The command's own binary, as Cargo builds it for this test.
const INVOICE: &str = env!("CARGO_BIN_EXE_invoice");

/// The ledger both apps write, by the name the app looks for.
const LEDGER: &str = "invoices.json";

/// One scratch directory of its own: a ledger no other test can see.
fn scratch(name: &str) -> PathBuf {
    let stamp = std::process::id();
    let path = std::env::temp_dir().join(format!("invoice-rs-{name}-{stamp}"));
    let _ = std::fs::remove_dir_all(&path);
    std::fs::create_dir_all(&path).expect("a scratch directory");
    path
}

/// One `invoice` line, run in `dir` with that directory's own ledger.
///
/// `INVOICE_FILE` is set rather than left to the default so a test never
/// depends on where the process happens to start.
fn invoice(dir: &Path, argv: &[&str]) -> Output {
    let mut command = Command::new(INVOICE);
    command.args(argv);
    command.current_dir(dir);
    command.env("INVOICE_FILE", dir.join(LEDGER));
    command.output().expect("the example binary runs")
}

/// A run's stdout, which every test here reads as text.
fn out(output: &Output) -> String {
    let bytes = output.stdout.clone();
    String::from_utf8(bytes).expect("stdout is text")
}

/// A run's stderr, which every test here reads as text.
fn err(output: &Output) -> String {
    let bytes = output.stderr.clone();
    String::from_utf8(bytes).expect("stderr is text")
}

/// The ledger a directory holds, once a run has written one.
fn ledger(dir: &Path) -> String {
    std::fs::read_to_string(dir.join(LEDGER)).expect("the ledger is written")
}

#[test]
fn the_new_invoice_opens_and_is_numbered_from_one() {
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
    let added = invoice(&dir, &["--json", "new", "Ada", "1200"]);
    assert!(added.status.success(), "{}", err(&added));
    // the file the Python twin would have written: two-space indent, one
    // trailing newline, fields in declaration order
    let want = concat!(
        "[\n  {\n    \"id\": 1,\n    \"customer\": \"Ada\",\n",
        "    \"amount\": 1200.0,\n    \"state\": \"open\"\n  }\n]\n",
    );
    assert_eq!(ledger(&dir), want);
}

#[test]
fn report_is_tsv_on_a_pipe() {
    let dir = scratch("report");
    let first = invoice(&dir, &["--json", "new", "Ada", "1200"]);
    assert!(first.status.success(), "{}", err(&first));
    let second = invoice(&dir, &["--json", "new", "Grace", "300.5"]);
    assert!(second.status.success(), "{}", err(&second));
    let report = invoice(&dir, &["report"]);
    assert!(report.status.success(), "{}", err(&report));
    let want = "customer\tcount\tamount\nAda\t1\t1200.0\nGrace\t1\t300.5\n";
    assert_eq!(out(&report), want);
}

#[test]
fn an_empty_ledger_counts_nothing_as_an_integer() {
    // Python's `sum([])` is the integer 0 and prints `0`, not `0.0`; the record
    // is the framework's to write, so the two apps have to agree on the spelling.
    let dir = scratch("empty-total");
    let total = invoice(&dir, &["total"]);
    assert!(total.status.success(), "{}", err(&total));
    let want = "invoices\t0\ntotal_draft\t0\ntotal_open\t0\ntotal_paid\t0\n";
    assert_eq!(out(&total), want);
    let json = invoice(&dir, &["--json", "total"]);
    let record = "{\"invoices\":0,\"total_draft\":0,\"total_open\":0,\"total_paid\":0}\n";
    assert_eq!(out(&json), record);
}

#[test]
fn a_move_backwards_is_refused_and_the_run_exits_five() {
    let dir = scratch("conflict");
    let added = invoice(&dir, &["--json", "new", "Ada", "1200"]);
    assert!(added.status.success(), "{}", err(&added));
    let paid = invoice(&dir, &["--json", "pay", "1"]);
    assert!(paid.status.success(), "{}", err(&paid));
    let again = invoice(&dir, &["pay", "1"]);
    assert_eq!(again.status.code(), Some(5));
    let text = err(&again);
    assert!(text.contains("invoice 1 is paid"), "{text}");
    assert!(text.contains("cannot move to paid"), "{text}");
    assert!(text.contains("hint: it is already paid"), "{text}");
}

#[test]
fn a_missing_invoice_is_not_found_and_the_run_exits_four() {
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
fn a_missing_token_is_a_usage_error_and_the_run_exits_two() {
    let dir = scratch("no-token");
    let asked = invoice(&dir, &["whoami"]);
    assert_eq!(asked.status.code(), Some(2));
    let text = err(&asked);
    assert!(text.contains("missing --token"), "{text}");
}

#[test]
fn the_apps_own_renderer_draws_the_invoice() {
    // The Python twin declares `invoice_text` and `summary_text`; the
    // pipeline asks for them before it draws anything itself (task-72), so
    // these are the same bytes `examples/invoice-py` writes.
    let dir = scratch("renderer");
    let added = invoice(&dir, &["new", "Ada Lovelace", "1200"]);
    assert!(added.status.success(), "{}", err(&added));
    assert_eq!(
        out(&added),
        "#1    Ada Lovelace            1200.00  open \u{2014} outstanding\n"
    );
    let listed = invoice(&dir, &["list"]);
    assert!(listed.status.success(), "{}", err(&listed));
    assert_eq!(out(&listed), out(&added));
    let summary = invoice(&dir, &["summary"]);
    assert!(summary.status.success(), "{}", err(&summary));
    assert_eq!(
        out(&summary),
        "Ada Lovelace          1200.00  (1 invoice)\n"
    );
}

#[test]
fn the_underscore_spelling_reaches_the_same_option() {
    // The facade derives `--as-draft` from the parameter `as_draft`, the way
    // Python does, and the parser answers to both spellings (task-73).
    let dir = scratch("spelling");
    let dashed = invoice(&dir, &["new", "Ada Lovelace", "1200", "--as-draft"]);
    assert!(dashed.status.success(), "{}", err(&dashed));
    let underscored = invoice(&dir, &["new", "Grace Hopper", "300.5", "--as_draft"]);
    assert!(underscored.status.success(), "{}", err(&underscored));
    let drawn = out(&underscored);
    assert!(drawn.starts_with("#2    Grace Hopper"), "{drawn}");
    assert!(drawn.contains("draft"), "{drawn}");
}

#[test]
fn a_dry_run_declares_the_write_and_makes_none() {
    // The plan the Python app takes (`plan: Plan`): the step is recorded, the
    // ledger is not written, and the before hook says so (task-72, AC#3).
    let dir = scratch("dry-run");
    let ledger = dir.join("ledger.json");
    let run = invoice(&dir, &["--dry-run", "new", "Ada Lovelace", "1200"]);
    assert!(run.status.success(), "{}", err(&run));
    let planned = "would add an invoice for Ada Lovelace (1200.00), open\n";
    assert_eq!(out(&run), planned);
    let said = err(&run);
    let announced = said.contains("(dry run: nothing will be written)");
    assert!(announced, "{said}");
    assert!(!ledger.exists(), "a dry run wrote the ledger");
    // The ledger is still empty, so the real run makes invoice number one.
    let real = invoice(&dir, &["new", "Ada Lovelace", "1200"]);
    let drawn = out(&real);
    assert!(drawn.starts_with("#1    Ada Lovelace"), "{drawn}");
}

#[test]
fn macro_declarations_keep_the_invoice_ir_contract() {
    let app = <Invoices as Application>::app();
    let full = app.document().node.full.as_ref().expect("the app builds");
    let names: Vec<&str> = full
        .commands
        .iter()
        .map(|command| command.name.as_str())
        .collect();
    assert_eq!(
        names,
        [
            "new", "list", "show", "send", "pay", "total", "report", "whoami", "summary",
        ]
    );
    assert!(
        full.hooks
            .iter()
            .any(|hook| hook.qualname.as_deref() == Some("announce"))
    );
    assert!(
        full.hooks
            .iter()
            .any(|hook| hook.qualname.as_deref() == Some("summarise"))
    );
    assert!(
        full.renderers
            .iter()
            .any(|renderer| renderer.name == "Invoice")
    );
    assert!(
        full.renderers
            .iter()
            .any(|renderer| renderer.name == "SummaryRow")
    );

    let new = full
        .commands
        .iter()
        .find(|command| command.name == "new")
        .expect("new is declared");
    assert_eq!(new.command.module.as_deref(), Some("invoice"));
    assert_eq!(new.command.depends.len(), 1);
    let dependency = &new.command.depends[0];
    assert_eq!(dependency.name, "get_store");
    assert_eq!(dependency.module.as_deref(), Some("invoice"));
    assert_eq!(dependency.qualname.as_deref(), Some("get_store"));
    assert!(
        new.command
            .params
            .iter()
            .all(|param| { param.name != "plan" && param.name != "store_path" })
    );

    let whoami = full
        .commands
        .iter()
        .find(|command| command.name == "whoami")
        .expect("whoami is declared");
    let token = whoami
        .command
        .params
        .iter()
        .find(|param| param.name == "token")
        .expect("token is declared");
    assert!(token.secret);
    assert_eq!(token.env.as_deref(), Some("INVOICE_TOKEN"));
}
