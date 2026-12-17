"""Running the command line of ``narthex`` itself, as a feature says."""

from __future__ import annotations

import shlex
from typing import TYPE_CHECKING

from pytest_bdd import given, parsers, then, when
from tests.cli.support import run
from tests.support import Result, Sandbox

if TYPE_CHECKING:
    from pathlib import Path

#: A terminal wide enough that a sentence in an error tree does not wrap.
WIDE = "1000"


@when(parsers.parse('I run "narthex {command}"'), target_fixture="result")
def i_run(command: str) -> Result:
    """One ``narthex`` command line, run in the project itself."""
    return Result(*run(*shlex.split(command)))


@when(parsers.parse('I run "narthex {command}" in a directory of its own'), target_fixture="result")
def i_run_in_a_directory_of_its_own(sandbox: Sandbox, command: str) -> Result:
    """One ``narthex`` command line, run in a directory that holds nothing else.

    Wide, because the scenarios that use this one assert on a sentence of the
    error tree -- ``already exists`` -- and the tree wraps the sentence to the
    width it is given, around a path whose length is pytest's business.
    """
    return Result(*run(*shlex.split(command), cwd=sandbox.tmp, env={"COLUMNS": WIDE}))


@then(parsers.parse('the file "{name}" exists'))
def the_file_exists(sandbox: Sandbox, name: str) -> None:
    assert (sandbox.tmp / name).is_file()


@then(parsers.parse('there is no file "{name}"'))
def there_is_no_file(sandbox: Sandbox, name: str) -> None:
    assert not (sandbox.tmp / name).exists()


@then(parsers.parse('the file "{name}" holds {text}'))
def the_file_holds(sandbox: Sandbox, name: str, text: str) -> None:
    assert (sandbox.tmp / name).read_text(encoding="utf-8") == text + "\n"


@then(parsers.parse('the file "{name}" contains {text}'))
def the_file_contains(sandbox: Sandbox, name: str, text: str) -> None:
    assert text in (sandbox.tmp / name).read_text(encoding="utf-8")


@given(parsers.parse('the project "{name}" is scaffolded'), target_fixture="project")
def the_project_is_scaffolded(sandbox: Sandbox, name: str) -> Path:
    """A tool written by ``narthex new``, in the sandbox, ready to be added to."""
    code, _, out, err = run("new", name, cwd=sandbox.tmp)
    assert code == 0, err
    return sandbox.tmp / name


@given(parsers.parse('the project "{name}" already has the command "{path}"'))
def the_project_already_has_the_command(project: Path, name: str, path: str) -> None:
    """The module ``narthex add`` would write, written by the command itself."""
    code, _, out, err = run("add", path, cwd=project)
    assert code == 0, err


@when(parsers.parse('I run "narthex {command}" in that project'), target_fixture="result")
def i_run_in_that_project(project: Path, command: str) -> Result:
    """One ``narthex`` command line, run in the project the scenario scaffolded."""
    return Result(*run(*shlex.split(command), cwd=project, env={"COLUMNS": WIDE}))


@then(parsers.parse('the output does not say "{text}"'))
def the_output_does_not_say(result: Result, text: str) -> None:
    assert not result.out.strip() or text not in result.out


@then(parsers.parse('the file in the project "{name}" exists'))
def the_file_in_the_project_exists(project: Path, name: str) -> None:
    """A file the scenario's own project holds, named by its path inside that project."""
    assert (project / name).is_file(), f"{name} is not in {project}"


@then(parsers.parse('the file in the project "{name}" contains "{text}"'))
def the_file_in_the_project_contains(project: Path, name: str, text: str) -> None:
    assert text in (project / name).read_text(encoding="utf-8")


@then(parsers.re(r'the file in the project "(?P<name>.+)" holds the docstring "(?P<text>.+)"'))
def the_file_in_the_project_holds_the_docstring(project: Path, name: str, text: str) -> None:
    """The first line of the module is its docstring, and it names the command.

    The rendered docstring wraps the path in RST double backticks; the scenario
    names the words, and this says they are there rather than spelling the marks.
    """
    first = (project / name).read_text(encoding="utf-8").splitlines()[0]
    assert first.startswith('"""')
    assert text.replace("``", "") in first.replace("``", "")
