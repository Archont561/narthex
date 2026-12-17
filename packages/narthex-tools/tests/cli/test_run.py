"""``narthex run``: a command of a target, run in this process.

Run from the project root::

    pytest
"""

from __future__ import annotations

import io
from typing import TYPE_CHECKING

from tests.cli.support import DEMO_CLI, DEMO_PYPROJECT

from narthex_tools.cli import app

if TYPE_CHECKING:
    from tests.support import Sandbox


class TestRun:
    def test_a_command_of_the_target_runs_and_its_code_is_passed_on(self, sandbox: Sandbox) -> None:
        sandbox.project({"pyproject.toml": DEMO_PYPROJECT, "src/demo/__init__.py": "", "src/demo/cli.py": DEMO_CLI})
        out, err = io.StringIO(), io.StringIO()
        code, records = app.invoke(["run", ".", "--args", "hello"], stdout=out, stderr=err, cwd=sandbox.tmp)
        assert code == 0
        assert out.getvalue() == "hello\n"
        assert records == []
        code, _ = app.invoke(["run", ".", "--args", "nope"], stdout=out, stderr=err, cwd=sandbox.tmp)
        assert code == 2
        assert "unknown command 'nope'" in err.getvalue()
        assert "SystemExit" not in err.getvalue()
