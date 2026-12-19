"""Require GitHub Actions run steps to delegate through Pixi and Crossgrain."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

import yaml  # type: ignore[import-untyped]

ROOT = Path(__file__).resolve().parents[3]
WORKFLOWS = ROOT / ".github" / "workflows"
_ENVIRONMENT = r"(?:[A-Za-z0-9_-]+|\$\{\{\s*matrix\.pixi-environment\s*\}\})"
_TASK = r"[A-Za-z0-9_:-]+"
_RUN_COMMAND = re.compile(rf"pixi run --locked -e {_ENVIRONMENT} crossgrain run {_TASK}\Z")


def validate_workflow_text(source: str, path: str = "<workflow>") -> list[str]:
    """Return line-specific violations for workflow `run` steps in one YAML source."""
    try:
        document: Any = yaml.compose(source)
    except yaml.YAMLError as exc:
        return [f"{path}: invalid workflow YAML: {exc}"]

    if document is None:
        return [f"{path}: workflow file is empty"]

    errors: list[str] = []

    def visit(node: Any) -> None:
        if isinstance(node, yaml.MappingNode):
            for key_node, value_node in node.value:
                if isinstance(key_node, yaml.ScalarNode) and key_node.value == "run":
                    line = value_node.start_mark.line + 1
                    if isinstance(value_node, yaml.ScalarNode):
                        command = value_node.value
                        if value_node.style in ("|", ">") or "\n" in command or "\r" in command:
                            errors.append(f"{path}:{line}: multiline run blocks are forbidden")
                        elif _RUN_COMMAND.fullmatch(command):
                            pass
                        else:
                            errors.append(f"{path}:{line}: expected one line of `pixi run --locked -e <env> crossgrain run <task>`")
                    else:
                        errors.append(f"{path}:{line}: run must be one inline scalar")
                visit(value_node)
        elif isinstance(node, yaml.SequenceNode):
            for item in node.value:
                visit(item)

    visit(document)
    return errors


def check_workflows(paths: list[Path]) -> list[str]:
    """Validate every workflow file and return all reported violations."""
    errors: list[str] = []
    for path in paths:
        try:
            source = path.read_text(encoding="utf-8")
        except OSError as exc:
            errors.append(f"{path}: cannot read workflow: {exc}")
            continue
        errors.extend(validate_workflow_text(source, str(path)))
    return errors


def main() -> int:
    """Lint all hand-maintained GitHub Actions workflow files."""
    paths = sorted((*WORKFLOWS.glob("*.yml"), *WORKFLOWS.glob("*.yaml")))
    if not paths:
        print(f"No GitHub Actions workflows found under {WORKFLOWS}", file=sys.stderr)
        return 1

    errors = check_workflows(paths)
    if errors:
        print("GitHub Actions run-step style violations:", file=sys.stderr)
        for error in errors:
            print(f"  {error}", file=sys.stderr)
        return 1

    print(f"All workflow run steps use one-line Pixi/Crossgrain commands ({len(paths)} workflows).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
