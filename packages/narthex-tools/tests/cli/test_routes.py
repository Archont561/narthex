"""``narthex routes`` and ``narthex deps``: two readings of one app's tree.

Run from the project root::

    pytest
"""

from __future__ import annotations

import json

from pytest_bdd import scenarios
from tests.cli.support import run

scenarios("cli/routes.feature")
scenarios("cli/deps.feature")


class TestRoutes:
    def test_one_record_per_command(self) -> None:
        code, records, out, _ = run("--json", "routes")
        assert code == 0
        routes = json.loads(out)
        assert {route["command"] for route in routes} >= {"routes", "check", "deps"}
        assert all(route["path"][0] == "narthex" for route in routes)

    def test_a_route_says_where_it_is_defined(self) -> None:
        code, _, out, _ = run("--json", "routes")
        assert code == 0
        route = next(item for item in json.loads(out) if item["command"] == "routes")
        assert route["file"] == "src/narthex_tools/commands/routes.py"
        assert route["line"] > 0

    def test_no_route_claims_http(self) -> None:
        code, _, out, _ = run("--json", "routes")
        assert code == 0
        assert [route for route in json.loads(out) if route["has_http"]] == []


class TestDeps:
    def test_one_record_per_command_and_dependency(self) -> None:
        code, _, out, _ = run("--json", "deps")
        assert code == 0
        records = json.loads(out)
        assert records
        assert all(set(item) == {"command", "name", "module", "returns", "cached", "file", "line"} for item in records)

    def test_why_narrows_to_one_provider(self) -> None:
        code, _, out, _ = run("--json", "deps", "--why", "get_scaffold_service")
        assert code == 0
        records = json.loads(out)
        assert {item["name"] for item in records} == {"get_scaffold_service"}
        assert {item["command"] for item in records} == {"add", "new"}
