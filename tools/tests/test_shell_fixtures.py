"""The rendering the Rust host is held to is the reference's own (task-94).

`conformance/shell/scripts.json` is generated from the templates in
`packages/narthex/src/narthex/shell/templates/`, and
`crates/narthex/tests/shell_scripts.rs` compares what the Rust host renders with
it. That makes the file a two-sided contract, so it may not drift from the
templates it claims to be: a template that changes without the file being
regenerated would leave the Rust host proven against yesterday's scripts.
"""

from __future__ import annotations

import json

from narthex_repo.shell_fixtures import PATH, fixtures, render


def test_the_committed_rendering_is_what_the_templates_render() -> None:
    committed = (PATH.parents[2] / PATH).read_text(encoding="utf-8")
    assert committed == render(), f"{PATH} does not match the templates; run `python -m narthex_repo.shell_fixtures --write`"


def test_the_rendering_covers_both_shapes_of_a_name() -> None:
    """A dash becomes an underscore in a function name, so a name without one
    would let a wrong substitution pass the Rust side."""
    apps = fixtures()["apps"]
    assert "invoice-demo" in apps
    assert "narthex" in apps
    scripts = apps["invoice-demo"]["scripts"]
    assert "_invoice_demo_complete()" in scripts["bash"]
    assert "_invoice_demo()" in scripts["zsh"]


def test_every_shell_is_recorded_with_its_paths_and_next_steps() -> None:
    record = fixtures()["apps"]["invoice-demo"]
    assert sorted(record["scripts"]) == ["bash", "fish", "powershell", "zsh"]
    names = [shell["name"] for shell in record["shells"]]
    assert names == ["bash", "zsh", "fish", "powershell"]
    for shell in record["shells"]:
        assert shell["filename"]
        assert shell["path"].startswith("/home/ada/")
        assert shell["next_steps"], shell["name"]
    assert record["readme"].startswith("# Shell completion for invoice-demo\n")


def test_a_changed_rendering_is_a_changed_file() -> None:
    """The guard is worth what it costs only if a difference shows: renaming an
    application in the record is enough to make the committed bytes wrong."""
    original = render()
    changed = original.replace('"invoice-demo.bash"', '"other.bash"')
    assert changed != original
    assert json.loads(changed)["apps"]["invoice-demo"]
