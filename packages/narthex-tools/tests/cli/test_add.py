"""``narthex add``: one command module in a project that already exists.

Run from the project root::

    pytest
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from pytest_bdd import scenarios
from tests.cli.support import run

if TYPE_CHECKING:
    from tests.support import Sandbox

scenarios("cli/add.feature")


class TestAdd:
    def test_the_module_is_written_under_the_package(self, sandbox: Sandbox) -> None:
        """The module lands where the registration will look for it, and says where."""
        code, _, _, err = run("new", "shop", cwd=sandbox.tmp)
        assert code == 0, err
        project = sandbox.tmp / "shop"
        code, _, out, err = run("add", "users/search", cwd=project)
        assert code == 0, err
        written = project / "src/shop/commands/users/search.py"
        assert written.is_file()
        assert "def search(" in written.read_text(encoding="utf-8")
        assert "wrote " in out or "wrote " in err

    def test_the_package_is_found_without_being_named(self, sandbox: Sandbox) -> None:
        """One directory under ``src`` is the package; naming it is only for the odd layout."""
        code, _, _, err = run("new", "shop", cwd=sandbox.tmp)
        assert code == 0, err
        code, _, _, err = run("add", "goodbye", cwd=sandbox.tmp / "shop")
        assert code == 0, err
        assert (sandbox.tmp / "shop/src/shop/commands/goodbye.py").is_file()

    def test_a_project_with_no_src_says_so(self, sandbox: Sandbox) -> None:
        code, _, _, err = run("add", "hello", cwd=sandbox.tmp)
        assert code == 4
        assert "no single package under" in err

    def test_an_explicit_package_is_used_as_given(self, sandbox: Sandbox) -> None:
        code, _, _, err = run("new", "shop", cwd=sandbox.tmp)
        assert code == 0, err
        code, _, _, err = run("add", "goodbye", "--package", "shop", cwd=sandbox.tmp / "shop")
        assert code == 0, err
        assert (sandbox.tmp / "shop/src/shop/commands/goodbye.py").is_file()
