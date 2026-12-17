"""What every test has.

``run`` runs one command line of an app in-process, and it *is* ``narthex.testing.run``:
the harness these scenarios are written with is the one an app author's tests use, so a
change to the public API shows up here first. The two guards keep the registries of the
framework clean: a conversion or a codec that a test declares is unregistered when the
test is over, whatever order the tests run in.
"""

from __future__ import annotations

import json
import shlex
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from hypothesis import settings
from pytest_bdd import parsers, then, when
from tests.support import Result, Run, Sandbox, says

from narthex import App, codec, converter, testing

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

settings.register_profile("narthex", deadline=None, max_examples=100)
settings.load_profile("narthex")

# The scenario goldens: every step that asserts its answer records the run it asserted
# about, and ``pytest --goldens`` compares it with the file (see tests/goldens.py).
pytest_plugins = ["tests.goldens"]


# The steps that end a scenario. A ``When`` step leaves what the command line produced
# in the ``result`` fixture, as a ``Result``; these steps say what is expected of it.


@then(parsers.parse("the exit code is {code:d}"))
def the_exit_code_is(result: Result, code: int) -> None:
    assert result.code == code


@then(parsers.parse('the output is "{text}"'))
def the_output_is(result: Result, text: str) -> None:
    assert result.out == text + "\n"


@then(parsers.parse('the output says "{text}"'))
def the_output_says(result: Result, text: str) -> None:
    assert says(result.out, text)


@then(parsers.parse('the error says "{text}"'))
def the_error_says(result: Result, text: str) -> None:
    assert says(result.err, text)


@then(parsers.parse('the output holds "{text}"'))
def the_output_holds(result: Result, text: str) -> None:
    assert text in result.out


@then(parsers.parse('the output does not hold "{text}"'))
def the_output_does_not_hold(result: Result, text: str) -> None:
    """What a secret may never do: a canary in the output is a leak, wherever it is."""
    assert text not in result.out


@then(parsers.parse('the error does not hold "{text}"'))
def the_error_does_not_hold(result: Result, text: str) -> None:
    assert text not in result.err


@then(parsers.parse("the record is {record}"))
def the_record_is(result: Result, record: str) -> None:
    assert result.records == [json.loads(record)]


# Common steps live here; a nearer conftest or test module can override one when
# a feature needs a different harness or fixture.
@when(parsers.parse('I run "{command}"'), target_fixture="result")
def i_run(run: Run, app: App[Any], command: str) -> Result:
    """Run a command line through the public in-process harness."""
    return Result(*run(app, *shlex.split(command)))


@when("I ask the app for its IR", target_fixture="document")
def i_ask_the_app_for_its_ir(app: App[Any]) -> dict[str, Any]:
    return app.ir()


@then("the output is:")
def the_output_is_exactly(result: Result, docstring: str) -> None:
    """Pin the whole output, including the newline at its end."""
    assert result.out == docstring + "\n"


@then(parsers.parse('the order was "{order}"'))
def the_order_was(log: list[str], order: str) -> None:
    assert log == [item.strip() for item in order.split(",")]


@pytest.fixture
def run() -> Run:
    """Run one command line of an app: the public harness of ``narthex.testing``, which is what these scenarios are for."""

    def invoke(
        app: App[Any],
        *argv: str,
        stdin: str = "",
        env: Mapping[str, str] | None = None,
        interactive: bool = False,
        cwd: str | Path = ".",
        width: int | None = None,
    ) -> tuple[int, list[Any], str, str]:
        result = testing.run(app, *argv, stdin=stdin, env=env, interactive=interactive, cwd=cwd, width=width)
        return result.code, result.records, result.out, result.err

    return invoke


@pytest.fixture
def sandbox(tmp_path: Path) -> Iterator[Sandbox]:
    """A directory of its own: what is imported from there is forgotten afterwards."""
    paths = list(sys.path)
    yield Sandbox(tmp_path)
    for name, module in list(sys.modules.items()):
        origin = getattr(module, "__file__", None)
        if isinstance(origin, str) and Path(origin).is_relative_to(tmp_path):
            del sys.modules[name]
    sys.path[:] = paths


@pytest.fixture(autouse=True)
def _conversions() -> Iterator[None]:
    """A conversion declared in a test is unregistered from the converter afterwards."""
    before = [item.fn for item in converter.conversions]
    yield
    for item in converter.conversions:
        if item.fn not in before:
            converter.unregister(item.fn)


@pytest.fixture(autouse=True)
def _codecs() -> Iterator[None]:
    """A codec declared in a test is unregistered from the codecs afterwards."""
    before = {item.fn for item in codec.registered("text")} | {item.fn for item in codec.registered("json")}
    yield
    for item in [*codec.registered("text"), *codec.registered("json")]:
        if item.fn not in before:
            codec.unregister(item.fn)
