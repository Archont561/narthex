"""The workflow gate rejects direct or multiline commands."""

from __future__ import annotations

from narthex_repo.workflow_run_lint import validate_workflow_text


def workflow_with_run(run_step: str) -> str:
    """Wrap one run step in a minimal workflow document."""
    return f"""name: test
on: push
jobs:
  check:
    steps:
      - {run_step}
"""


def test_accepts_one_line_crossgrain_task() -> None:
    """Static and matrix Pixi environments both route through a named task."""
    static = workflow_with_run("run: pixi run --locked -e lint crossgrain run check")
    matrix = workflow_with_run("run: pixi run --locked -e ${{ matrix.pixi-environment }} crossgrain run ci-python-compatibility")

    assert validate_workflow_text(static) == []
    assert validate_workflow_text(matrix) == []


def test_rejects_direct_shell_commands() -> None:
    """Workflow steps cannot bypass Pixi and Crossgrain with an inline shell command."""
    source = workflow_with_run("run: python -m pytest")

    errors = validate_workflow_text(source)

    assert len(errors) == 1
    assert "pixi run --locked" in errors[0]


def test_rejects_block_scalar_even_when_its_value_has_one_command() -> None:
    """A YAML block scalar is not a workflow one-liner."""
    source = workflow_with_run("run: >-\n          pixi run --locked -e lint crossgrain run check")

    errors = validate_workflow_text(source)

    assert len(errors) == 1
    assert "multiline run blocks are forbidden" in errors[0]


def test_rejects_multiline_shell_script() -> None:
    """Multiline shell logic must move behind a Crossgrain task."""
    source = workflow_with_run("run: |\n          echo start\n          pixi run --locked -e lint crossgrain run check")

    errors = validate_workflow_text(source)

    assert len(errors) == 1
    assert "multiline run blocks are forbidden" in errors[0]
