"""The linter: what it reads, and what it finds in the source of a command.

Run from the project root::

    pytest
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pytest_bdd import given, parsers, scenarios, then

from narthex_tools.cli.services import linter

if TYPE_CHECKING:
    from narthex.core.problems import Finding

scenarios("cli/secret-inputs.feature")


class TestLinter:
    """The linter reads a document: a descriptor with a ``source`` is all it needs."""

    def findings(self, source: str) -> list[Finding]:
        descriptor: dict[str, Any] = {
            "name": "cmd",
            "summary": "A command.",
            "params": [],
            "file": "tool.py",
            "line": 10,
            "source": source,
        }
        return linter.lint_command(descriptor, ("tool", "cmd"))

    def test_what_the_engine_owns_is_reported(self) -> None:
        found = self.findings(
            "def cmd(ctx):\n    print('hi')\n    answer = input('name? ')\n    asyncio.run(work())\n    return sys.argv[1], answer\n"
        )
        assert [item.line for item in found] == [11, 12, 13, 14]
        assert found[0].message.startswith("print() writes to the process's stdout")
        assert found[1].message.startswith("input() prompts outside the host")
        assert found[2].message.startswith("a handler already runs on the engine's event loop")
        assert found[3].message.startswith("the engine owns the command line")
        assert (found[0].location, found[0].where) == ("tool.py:11", "tool cmd")

    def test_a_default_that_every_invocation_shares_is_reported(self) -> None:
        found = self.findings(
            "def cmd(\n"
            "    tags: list[str] = [],\n"
            "    extra: dict[str, str] = Field(default={}),\n"
            "    fine: list[str] = Field(default_factory=list),\n"
            "    also_fine: int = 1,\n"
            ") -> None:\n"
            "    pass\n"
        )
        assert [item.line for item in found] == [11, 12]
        assert "the default of tags is one mutable object" in found[0].message
        assert "a mutable default is one object shared by every invocation" in found[1].message

    def test_an_except_that_swallows_the_interrupt_is_reported(self) -> None:
        found = self.findings(
            "def cmd(ctx):\n"
            "    try:\n"
            "        work()\n"
            "    except:\n"
            "        pass\n"
            "    try:\n"
            "        work()\n"
            "    except BaseException:\n"
            "        raise\n"
            "    try:\n"
            "        work()\n"
            "    except Exception:\n"
            "        raise\n"
        )
        assert [item.line for item in found] == [13, 17]
        assert all(item.message.startswith("a bare except swallows") for item in found)

    def test_a_clean_command_has_no_findings(self) -> None:
        source = "async def cmd(ctx, *, name: str = Field('world', help='Who')) -> str:\n    return f'Hello, {name}!'\n"
        assert self.findings(source) == []

    def test_a_command_whose_source_is_unknown_is_not_linted(self) -> None:
        descriptor: dict[str, Any] = {"name": "cmd", "summary": "A command.", "params": []}
        assert linter.lint_command(descriptor, ("tool", "cmd")) == []

    def test_source_that_does_not_parse_is_reported(self) -> None:
        found = self.findings("def cmd(:\n    pass\n")
        assert len(found) == 1
        assert found[0].message.startswith("cannot parse its source")

    def test_a_document_is_linted_from_its_top(self) -> None:
        report = linter.lint(
            {
                "ir": 1,
                "kind": "app",
                "name": "tool",
                "problems": [{"kind": "problem", "path": [], "message": "ping: a handler may not take *args or **kwargs"}],
            }
        )
        assert not report.ok
        assert [item.where for item in report.findings] == ["tool"]
        assert report.commands == 0

    def test_an_app_name_that_is_not_a_command_name_is_reported(self) -> None:
        report = linter.lint({"ir": 1, "name": "my tool", "problems": []})
        assert [item.message for item in report.findings] == ["is not a valid command name: it must start with a letter or digit and have no spaces"]


class TestFieldInAHandler:
    """A handler that declares an input with ``Field`` has not said whether it is an option or an argument."""

    def findings(self, source: str, params: list[dict[str, Any]]) -> list[Finding]:
        descriptor: dict[str, Any] = {
            "name": "cmd",
            "summary": "A command.",
            "params": params,
            "file": "tool.py",
            "line": 10,
            "source": source,
        }
        return linter.lint_command(descriptor, ("tool", "cmd"))

    def test_field_on_an_option_names_option(self) -> None:
        source = "def cmd(*, force: bool = Field(False, help='Force it')) -> None:\n    return None\n"
        params = [{"name": "force", "flag": "--force", "positional": False, "help": "Force it", "declared": "Field", "line": 1, "required": False}]
        found = [f for f in self.findings(source, params) if f.rule == "field-in-handler"]
        assert len(found) == 1
        assert "input --force is declared with Field(...), which a settings model uses; a handler declares it with Option(...)" in found[0].message

    def test_field_on_a_positional_names_argument(self) -> None:
        source = "def cmd(month: str = Field(...)) -> None:\n    return None\n"
        params = [{"name": "month", "flag": None, "positional": True, "help": "Month", "declared": "Field", "line": 1, "required": True}]
        found = [f for f in self.findings(source, params) if f.rule == "field-in-handler"]
        assert len(found) == 1
        assert "input <month> is declared with Field(...), which a settings model uses; a handler declares it with Argument(...)" in found[0].message

    def test_a_side_already_picked_is_not_a_finding(self) -> None:
        source = "def cmd(*, force: bool = Option(False, help='Force it')) -> None:\n    return None\n"
        params = [{"name": "force", "flag": "--force", "positional": False, "help": "Force it", "declared": "Option", "line": 1, "required": False}]
        assert [f for f in self.findings(source, params) if f.rule == "field-in-handler"] == []


class TestSecretOnTheCommandLine:
    """A secret that can only be typed is a secret in the shell history and in ``ps``."""

    def findings(self, params: list[dict[str, Any]]) -> list[Finding]:
        descriptor: dict[str, Any] = {
            "name": "cmd",
            "summary": "A command.",
            "params": params,
            "file": "tool.py",
            "line": 10,
            "source": "def cmd(*, token: str = Option(help='Token')) -> None:\n    return None\n",
        }
        return [f for f in linter.lint_command(descriptor, ("tool", "cmd")) if f.rule == "secret-on-the-command-line"]

    def token(self, **changes: Any) -> dict[str, Any]:
        """A secret option, with the fields a case changes."""
        param: dict[str, Any] = {
            "name": "token",
            "flag": "--token",
            "positional": False,
            "help": "The token",
            "secret": True,
            "required": False,
            "line": 1,
        }
        param.update(changes)
        return param

    def test_a_secret_with_no_variable_and_no_prompt_is_a_finding(self) -> None:
        found = self.findings([self.token()])
        assert len(found) == 1
        assert "is a secret with no env= and no prompt" in found[0].message
        assert "ps and the shell history" in found[0].message

    def test_the_finding_says_what_to_do(self) -> None:
        found = self.findings([self.token()])
        assert 'give it Option(env="...")' in found[0].message

    def test_a_secret_bound_to_a_variable_is_not_a_finding(self) -> None:
        assert self.findings([self.token(env="DEMO_TOKEN")]) == []

    def test_a_secret_that_is_prompted_for_is_not_a_finding(self) -> None:
        assert self.findings([self.token(prompt="The token")]) == []

    def test_an_input_that_is_not_secret_is_not_a_finding(self) -> None:
        assert self.findings([self.token(secret=False)]) == []


@given("an app whose secret input has no env= and no prompt", target_fixture="linter_yields")
def an_app_with_a_typable_secret() -> list[Finding]:
    descriptor: dict[str, Any] = {
        "name": "cmd",
        "summary": "A command.",
        "params": [{"name": "token", "flag": "--token", "positional": False, "help": "Token", "secret": True, "line": 1}],
        "file": "tool.py",
        "line": 10,
        "source": "def cmd(*, token: str = Option(help='Token')) -> None:\n    return None\n",
    }
    return linter.lint_command(descriptor, ("tool", "cmd"))


@given("an app whose secret input names an environment variable", target_fixture="linter_yields")
def an_app_with_a_bound_secret() -> list[Finding]:
    descriptor: dict[str, Any] = {
        "name": "cmd",
        "summary": "A command.",
        "params": [
            {
                "name": "token",
                "flag": "--token",
                "positional": False,
                "help": "Token",
                "secret": True,
                "env": "DEMO_TOKEN",
                "line": 1,
            }
        ],
        "file": "tool.py",
        "line": 10,
        "source": "def cmd(*, token: str = Option(env='DEMO_TOKEN', help='Token')) -> None:\n    return None\n",
    }
    return linter.lint_command(descriptor, ("tool", "cmd"))


@then(parsers.parse('the linter reports "{text}"'))
def the_linter_reports(linter_yields: list[Finding], text: str) -> None:
    said = [finding.message for finding in linter_yields if finding.rule == "secret-on-the-command-line"]
    assert any(text in message for message in said), said


@then("the linter reports nothing about it")
def the_linter_reports_nothing(linter_yields: list[Finding]) -> None:
    assert [f for f in linter_yields if f.rule == "secret-on-the-command-line"] == []
