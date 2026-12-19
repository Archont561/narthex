"""Checks for freshness detection of Crossgrain-generated package docs."""

from narthex_repo.check_crossgrain_docs import has_changes


def test_an_unchanged_crossgrain_dry_run_is_current() -> None:
    output = """Generate project documentation for narthex
readme template: builtin
agents template: builtin
Dry run; no workspace files changed.
"""
    assert not has_changes(output)


def test_requires_force_without_a_diff_is_still_current() -> None:
    output = """Requires --force to write: packages/narthex/README.md
(no file changes)
"""
    assert not has_changes(output)


def test_a_crossgrain_diff_marks_package_docs_stale() -> None:
    output = """Generate project documentation for narthex
Dry run; no workspace files changed.
--- packages/narthex/README.md
+++ packages/narthex/README.md
@@ -1 +1 @@
-old
+new
"""
    assert has_changes(output)
