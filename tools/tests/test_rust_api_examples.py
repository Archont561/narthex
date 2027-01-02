"""The Rust reference's examples are the tests (TASK-99 AC#4).

``docs/src/content/docs/reference/rust-api.mdx`` is the page a Rust author reads;
``crates/narthex/tests/rust_api_examples.rs`` is what the workspace compiles. The
two are the same snippets, and the generator is the only thing that writes the
second one -- so the rules worth pinning are the extraction (what a fence is, and
what its test is called) and the two answers: ``--check`` fails on drift, and
``write`` restores it.
"""

from __future__ import annotations

import shutil
from typing import TYPE_CHECKING

import pytest

from narthex_repo import rust_api_examples

if TYPE_CHECKING:
    from pathlib import Path

PAGE = (
    "\n".join(
        [
            "# The page",
            "",
            "## App",
            "",
            "```rust",
            "let one = 1;",
            "```",
            "",
            "## Where a declaration is written",
            "",
            "```rust",
            "let two = 2;",
            "let three = 3;",
            "```",
            "",
            "## The macros",
            "",
            "```rust",
            "let four = 4;",
            "```",
            "",
            "```rust",
            "let five = 5;",
            "```",
        ]
    )
    + "\n"
)


def test_every_fence_becomes_one_test_named_after_its_heading(tmp_path: Path) -> None:
    """A fence's test is the heading's slug; a second fence under it is numbered."""
    found = rust_api_examples.examples(PAGE)
    assert [example["name"] for example in found] == [
        "app",
        "where_a_declaration_is_written",
        "the_macros",
        "the_macros_2",
    ]
    assert [example["heading"] for example in found] == [
        "App",
        "Where a declaration is written",
        "The macros",
        "The macros",
    ]
    assert found[0]["body"].strip() == "let one = 1;"


def test_the_generated_file_gates_itself_to_the_features_it_needs(tmp_path: Path) -> None:
    """The examples name the runner and the macros, so the file is gated on both."""
    rendered = rust_api_examples.render(PAGE)
    assert '#![cfg(all(feature = "cli", feature = "macros"))]' in rendered
    assert "#[test]\nfn app() {\n    let one = 1;\n}" in rendered


def test_a_page_and_its_tests_drift_in_both_directions(tmp_path: Path) -> None:
    """Check fails before the write, passes after it, and fails when the page moves."""
    root = tmp_path
    (root / rust_api_examples.PAGE).parent.mkdir(parents=True)
    (root / rust_api_examples.PAGE).write_text(PAGE, encoding="utf-8")
    assert rust_api_examples.check(root) == 1  # the test file is not there yet
    assert rust_api_examples.write(root) == 0
    assert rust_api_examples.check(root) == 0
    (root / rust_api_examples.PAGE).write_text(PAGE.replace("let one = 1;", "let one = 2;"), encoding="utf-8")
    assert rust_api_examples.check(root) == 1
    assert rust_api_examples.write(root) == 0
    assert "let one = 2;" in (root / rust_api_examples.TESTS).read_text(encoding="utf-8")


def test_the_real_page_and_its_tests_agree() -> None:
    """The committed tree is the one the gate sees."""
    assert rust_api_examples.check() == 0


def test_the_file_is_formatted_so_the_workspace_formatter_agrees(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The generator formats with rustfmt, so `cargo fmt --check` has nothing to say."""
    monkeypatch.setattr(shutil, "which", lambda _: None)
    with pytest.raises(rust_api_examples.Missing, match="rustfmt is not on PATH"):
        rust_api_examples.formatted("fn main() {}")


def test_a_page_that_does_not_parse_is_named_with_its_error(tmp_path: Path) -> None:
    """rustfmt's refusal is the generator's failure, not a traceback."""
    with pytest.raises(rust_api_examples.Failed, match="rustfmt refused"):
        rust_api_examples.formatted("fn main() { let = ; }\n")
