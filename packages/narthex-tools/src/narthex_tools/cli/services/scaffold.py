"""The scaffold service: what ``narthex new`` writes, and where.

``narthex new`` takes it as ``Depends(get_scaffold)``. Replace it for one test
with ``app.dependency_overrides[get_scaffold] = lambda: FakeScaffold()``.

Nothing here imports the tool being created: the files are plain text, written
under the project root. Each is a Jinja2 template in ``templates/scaffold/``
beside this module, rendered with the tool's ``name`` and ``package``; the
directories of ``App(..., templates=...)`` are searched first, so a project
can change what ``narthex new`` writes with a file of the same name in
``templates/cli/scaffold/``. The generated tool has one command, one test for
it, and no dependencies beyond narthex.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

from narthex.core.errors import NarthexError
from narthex.core.vocabulary import valid_name
from narthex.runtime.context import AppContext  # noqa: TC001  # get_scaffold is a reflected dependency
from narthex_tools.cli.contracts.models import NewCommand, NewTool
from narthex_tools.cli.contracts.ports import ScaffoldPort  # noqa: TC001  # get_scaffold is a reflected dependency

if TYPE_CHECKING:
    from collections.abc import Sequence


class Scaffold:
    """The files of a new CLI tool: a project that runs as it is.

    ``overrides`` are the directories whose templates are rendered instead of
    the built-in ones of the same name.
    """

    def __init__(self, *, overrides: Sequence[Path] = ()) -> None:
        self.overrides = tuple(overrides)

    def plan(self, name: str, *, directory: str | None = None, package: str | None = None, cwd: Path) -> NewTool:
        """What a new tool called ``name`` would be: its package, its root under ``cwd``, and its files.

        ``directory`` is where to write the project (``./<name>`` by default) and
        ``package`` the import package (the name with dashes as underscores by
        default). A name that is not a command name, or a package that is not a
        Python identifier, is refused here.
        """
        import_name = package or name.replace("-", "_")
        if not valid_name(name):
            raise NarthexError(
                f"the name {name!r} is not a valid command name",
                hint="use letters, digits, dots, dashes and underscores",
            )
        if not import_name.isidentifier():
            raise NarthexError(f"the package {import_name!r} is not a valid Python identifier")
        from narthex.templating.environment import render

        templates = {
            "pyproject.toml": "pyproject.toml.j2",
            "README.md": "README.md.j2",
            ".gitignore": "gitignore.j2",
            f"src/{import_name}/__init__.py": "__init__.py.j2",
            f"src/{import_name}/__main__.py": "__main__.py.j2",
            f"src/{import_name}/cli.py": "cli.py.j2",
            "tests/test_cli.py": "test_cli.py.j2",
            "tests/test_features.py": "test_features.py.j2",
            "features/hello.feature": "features/hello.feature.j2",
        }
        files = {
            path: render(
                f"cli/scaffold/{template}",
                overrides=self.overrides,
                name=name,
                package=import_name,
                feature="hello",
            )
            for path, template in templates.items()
        }
        return NewTool(name, import_name, directory or name, cwd / (directory or name), files)

    def plan_command(self, path: str, *, root: Path, package: str) -> NewCommand:
        """What ``narthex add`` would write for ``path`` under ``root``.

        ``path`` is the words a person types, ``users/search``; the module is the
        snake_case of them, ``users/search.py`` under the package. The file holds
        the function only: registering it on the app is the project's own business,
        and a codemod that rewrites the app module would be a different command.
        """
        words = path.split("/")
        if any(not valid_name(word) for word in words):
            raise NarthexError(
                f"{path!r} is not a command path",
                hint="use letters, digits, dots, dashes and underscores, separated by /",
            )
        *groups, last = words
        relative = Path("src") / package / "commands" / Path(*groups) / f"{last.replace('-', '_')}.py"
        from narthex.templating.environment import render

        function = last.replace("-", "_")
        text = render("cli/scaffold/command.py.j2", overrides=self.overrides, path=path, function=function, summary=f"The {last} command.")
        return NewCommand(path=path, function=function, root=root, relative=relative, text=text)

    def write_command(self, command: NewCommand) -> Path:
        """Write the module of ``command``, creating the directories it needs."""
        written = command.root / command.relative
        written.parent.mkdir(parents=True, exist_ok=True)
        written.write_text(command.text, encoding="utf-8")
        return written

    def write(self, tool: NewTool) -> list[Path]:
        """Write the files of ``tool`` under its root, creating the directories they need; returns the paths written."""
        written: list[Path] = []
        for relative, text in tool.files.items():
            path = tool.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            written.append(path)
        return written


def get_scaffold(ctx: AppContext[Any]) -> ScaffoldPort:
    """The scaffold of the running ``narthex``: what ``Depends(get_scaffold)`` provides.

    It renders the templates of the directories ``narthex`` was declared with,
    ``App(..., templates=...)``.
    """
    return Scaffold(overrides=ctx.app.templates)
