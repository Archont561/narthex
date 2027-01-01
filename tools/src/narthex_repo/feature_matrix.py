"""The feature matrix as a contract the gate can fail (TASK-98, decision-29).

`conformance/feature-matrix.json` says which surfaces both faces share and which
the Python host owns. A row that is not `shared` is a loan against the future
unless it says who repays it: a backlog task that will move the row, or a reason
the classification is permanent. Nothing checked that, so a row could keep
claiming `python_host` long after the native implementation landed, or point at
a scenario the harness had dropped.

The rules live here rather than in the test so a test can hand them a mutated
copy and prove each one fails when it should.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path
    from typing import Any

SCHEMA_VERSION = 2
MATRIX = "conformance/feature-matrix.json"
SCRIPT = "conformance/invoices/script.json"
TASKS = "backlog/tasks"
SERVICES = "packages/narthex/src/narthex"

# Which row owns which service group. A group the app mounts without an entry
# here is a surface nobody classified, which is exactly what this table exists
# to catch; `config` maps to the settings row because the settings service
# declares both.
SERVICE_ROWS = {
    "agents": "service.agents-mcp",
    "config": "service.settings",
    "shell": "service.shell-completion",
}

GROUP = re.compile(r'CommandGroup\(\s*"([a-z][a-z-]*)"')
TASK_IDENTIFIER = re.compile(r"^TASK-\d+$")


@dataclass(frozen=True)
class Context:
    """Everything the rules read, so a test can hand them a mutated copy."""

    root: Path
    document: dict[str, Any]
    task_statuses: dict[str, str]
    scenario_ids: dict[str, frozenset[str]]
    script_ids: frozenset[str]
    groups: dict[str, str]


def _identifiers(path: Path, *keys: str) -> frozenset[str]:
    """The `id` or `name` of every object under the first list key that exists."""
    data: Any = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return frozenset()
    for key in keys:
        items = data.get(key)
        if not isinstance(items, list):
            continue
        found = set()
        for item in items:
            if isinstance(item, dict):
                name = item.get("id") or item.get("name")
                if isinstance(name, str):
                    found.add(name)
        return frozenset(found)
    return frozenset()


def task_statuses(root: Path) -> dict[str, str]:
    """The status of every task the backlog carries, keyed by its identifier."""
    statuses: dict[str, str] = {}
    for path in sorted((root / TASKS).glob("*.md")):
        text = path.read_text(encoding="utf-8")
        identifier = re.search(r"^id:\s*(\S+)$", text, flags=re.MULTILINE)
        status = re.search(r"^status:\s*(.+?)\s*$", text, flags=re.MULTILINE)
        if identifier is not None and status is not None:
            statuses[identifier.group(1)] = status.group(1)
    return statuses


def service_groups(root: Path) -> dict[str, str]:
    """The command group each service package declares, keyed by package name."""
    groups: dict[str, str] = {}
    for path in sorted((root / SERVICES).glob("*/commands.py")):
        match = GROUP.search(path.read_text(encoding="utf-8"))
        if match is not None:
            groups[path.parent.name] = match.group(1)
    return groups


def context(root: Path) -> Context:
    """Read the matrix, the backlog and the suites the rows name."""
    document: dict[str, Any] = json.loads((root / MATRIX).read_text(encoding="utf-8"))
    rows = document.get("rows")
    if not isinstance(rows, list):
        raise TypeError(f"{MATRIX} has no rows list")
    suites = {row["suite"] for row in rows if isinstance(row, dict) and isinstance(row.get("suite"), str)}
    scenario_ids = {
        suite: _identifiers(root / suite, "cases", "scenarios")
        for suite in sorted(suites)
        if suite.endswith(".json") and (root / suite).is_file()
    }
    return Context(
        root=root,
        document=document,
        task_statuses=task_statuses(root),
        scenario_ids=scenario_ids,
        script_ids=_identifiers(root / SCRIPT, "scenarios"),
        groups=service_groups(root),
    )


def _closure_problems(where: Context, row: dict[str, Any]) -> list[str]:
    """A row that is not shared names the task that closes it, or why it never closes."""
    identifier = str(row["id"])
    closure = row.get("closure")
    if not isinstance(closure, dict):
        return [f"{identifier}: a row that is not shared must carry a closure with a kind"]
    kind = closure.get("kind")
    if kind == "task":
        task = closure.get("task")
        if not isinstance(task, str) or TASK_IDENTIFIER.match(task) is None:
            return [f"{identifier}: closure.task must name a task identifier"]
        status = where.task_statuses.get(task)
        if status is None:
            return [f"{identifier}: closure.task {task} is not a task in {TASKS}"]
        if status == "Done":
            return [
                f"{identifier}: {task} is Done and the row is still {row.get('classification')}; "
                f"move the row, or name the task that remains"
            ]
        return []
    if kind == "permanent":
        found: list[str] = []
        reason = closure.get("reason")
        reference = closure.get("reference")
        if not isinstance(reason, str) or not reason.strip():
            found.append(f"{identifier}: a permanent closure needs a reason")
        if not isinstance(reference, str) or not (where.root / reference).exists():
            found.append(f"{identifier}: a permanent closure needs a reference that exists")
        return found
    return [f"{identifier}: closure.kind is {kind!r}; expected task or permanent"]


def _scenario_problems(where: Context, row: dict[str, Any]) -> list[str]:
    """A scenario a row names is run by the suite the row names, or by the script."""
    identifier = str(row["id"])
    found: list[str] = []
    suite = row.get("suite")
    scenario = row.get("scenario")
    if isinstance(suite, str) and suite and not (where.root / suite).exists():
        found.append(f"{identifier}: suite {suite} does not exist")
    if isinstance(scenario, str) and scenario:
        known = set(where.script_ids) | set(where.scenario_ids.get(str(suite), frozenset()))
        if scenario not in known:
            found.append(f"{identifier}: scenario {scenario} is not run by {suite or 'the script'}")
    return found


def _service_problems(where: Context, identifiers: set[str]) -> list[str]:
    """Every mounted service group has a row, and every service row a group."""
    found: list[str] = []
    covered: set[str] = set()
    for module, group in sorted(where.groups.items()):
        row = SERVICE_ROWS.get(group)
        if row is None:
            found.append(f"service group {group!r} of {module} has no row in SERVICE_ROWS")
        elif row not in identifiers:
            found.append(f"service group {group!r} of {module} maps to {row}, which is not a row")
        else:
            covered.add(row)
    for row in sorted(identifiers):
        if row.startswith("service.") and row not in covered:
            found.append(f"{row} is a service row with no service group mounting it")
    return found


def problems(where: Context) -> list[str]:
    """Every way the matrix has stopped describing the tree."""
    document = where.document
    found: list[str] = []
    if document.get("schema_version") != SCHEMA_VERSION:
        found.append(
            f"schema_version is {document.get('schema_version')!r}; expected {SCHEMA_VERSION}"
        )
    closure_decision = document.get("closure_decision")
    if not isinstance(closure_decision, str) or not (where.root / "backlog" / "decisions").is_dir():
        found.append("closure_decision must name the decision that governs the closure rules")
    rows = document["rows"]
    identifiers = {str(row["id"]) for row in rows if isinstance(row, dict)}
    for row in rows:
        if row.get("classification") != "shared":
            found.extend(_closure_problems(where, row))
        found.extend(_scenario_problems(where, row))
    found.extend(_service_problems(where, identifiers))
    return found
