"""The scaffold service: what ``narthex new`` writes, and where.

``narthex new`` takes it as ``Depends(get_scaffold)``. Replace it for one test
with ``app.dependency_overrides[get_scaffold] = lambda: FakeScaffold()``.

Nothing here imports the tool being created: the files are plain text, written
under the project root. Each is a Jinja2 template in ``adapters/templates/scaffold/``,
rendered with the tool's ``name`` and ``package``; the directories of
``App(..., templates=...)`` are searched first, so a project can change what
``narthex new`` writes with a file of the same logical name in
``templates/cli/scaffold/``. The generated tool has one command, one test for
it, and no dependencies beyond narthex.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

from narthex_tools.adapters.template import render as default_render
from narthex_tools.contracts.records import GeneratedFile, NewCommand, NewTool, ToolConflict, ToolError, valid_name

if TYPE_CHECKING:
    from collections.abc import Sequence


class ErrorFactory(Protocol):
    """The public or internal exception constructor injected at the provider edge."""

    def __call__(self, message: str, *, hint: str | None = None) -> Exception: ...


class Scaffold:
    """The files of a new CLI tool: a project that runs as it is.

    ``overrides`` are the directories whose templates are rendered instead of
    the built-in ones of the same name.
    """

    def __init__(
        self,
        *,
        overrides: Sequence[Path] = (),
        renderer: Any = None,
        error_type: ErrorFactory = ToolError,
        conflict_type: ErrorFactory = ToolConflict,
    ) -> None:
        self.overrides = tuple(overrides)
        self._render = renderer or default_render
        self._error_type = error_type
        self._conflict_type = conflict_type

    def plan(self, name: str, *, directory: str | None = None, package: str | None = None, cwd: Path) -> NewTool:
        """What a new tool called ``name`` would be: its package, its root under ``cwd``, and its files.

        ``directory`` is where to write the project (``./<name>`` by default) and
        ``package`` the import package (the name with dashes as underscores by
        default). A name that is not a command name, or a package that is not a
        Python identifier, is refused here.
        """
        import_name = package or name.replace("-", "_")
        if not valid_name(name):
            raise self._error_type(
                f"the name {name!r} is not a valid command name",
                hint="use letters, digits, dots, dashes and underscores",
            )
        if not import_name.isidentifier():
            raise self._error_type(f"the package {import_name!r} is not a valid Python identifier")
        render = self._render

        package_templates = {
            "__init__.py": "__init__.py.j2",
            "__main__.py": "__main__.py.j2",
            "app.py": "app.py.j2",
            "providers.py": "providers.py.j2",
            "converters.py": "converters.py.j2",
            "context.py": "context.py.j2",
            "settings.py": "settings.py.j2",
            "commands/__init__.py": "commands/__init__.py.j2",
            "commands/hello.py": "commands/hello.py.j2",
            "contracts/__init__.py": "contracts/__init__.py.j2",
            "contracts/ports.py": "contracts/ports.py.j2",
            "contracts/records.py": "contracts/records.py.j2",
            "domain/__init__.py": "domain/__init__.py.j2",
            "services/__init__.py": "services/__init__.py.j2",
            "adapters/__init__.py": "adapters/__init__.py.j2",
        }
        templates = {
            "pyproject.toml": "pyproject.toml.j2",
            "README.md": "README.md.j2",
            ".gitignore": "gitignore.j2",
            **{f"src/{import_name}/{path}": template for path, template in package_templates.items()},
            "tests/test_cli.py": "test_cli.py.j2",
            "tests/test_features.py": "test_features.py.j2",
            "features/hello.feature": "features/hello.feature.j2",
        }
        context: dict[str, Any] = {"overrides": self.overrides, "name": name, "package": import_name, "feature": "hello"}
        files = {path: render(f"cli/scaffold/{template}", **context) for path, template in templates.items() if path != "pyproject.toml"}
        generated = {
            path: GeneratedFile(
                path=path,
                template=f"cli/scaffold/{templates[path]}",
                sha256=hashlib.sha256(files[path].encode("utf-8")).hexdigest(),
            )
            for path in (f"src/{import_name}/__init__.py", f"src/{import_name}/__main__.py")
        }
        pyproject = render("cli/scaffold/pyproject.toml.j2", generated=tuple(generated.values()), **context)
        return NewTool(
            name,
            import_name,
            directory or name,
            cwd / (directory or name),
            {"pyproject.toml": pyproject, **files},
            generated,
        )

    def plan_command(self, path: str, *, root: Path, package: str) -> NewCommand:
        """What ``narthex add`` would write for ``path`` under ``root``.

        ``path`` is the words a person types, ``users/search``; the module is the
        snake_case of them, ``users/search.py`` under the package. The file holds
        the function only: registering it on the app is the project's own business,
        and a codemod that rewrites the app module would be a different command.
        """
        words = path.split("/")
        if any(not valid_name(word) for word in words):
            raise self._error_type(
                f"{path!r} is not a command path",
                hint="use letters, digits, dots, dashes and underscores, separated by /",
            )
        *groups, last = words
        relative = Path("src") / package / "commands" / Path(*groups) / f"{last.replace('-', '_')}.py"
        render = self._render

        function = last.replace("-", "_")
        text = render("cli/scaffold/command.py.j2", overrides=self.overrides, path=path, function=function, summary=f"The {last} command.")
        return NewCommand(path=path, function=function, root=root, relative=relative, text=text)

    def write_command(self, command: NewCommand) -> Path:
        """Write the module of ``command``, creating the directories it needs."""
        written = command.root / command.relative
        written.parent.mkdir(parents=True, exist_ok=True)
        written.write_text(command.text, encoding="utf-8")
        return written

    def write(self, tool: NewTool, *, force: bool | None = None) -> list[Path]:
        """Write missing or explicitly forced files, returning the paths actually written.

        Identical files are left untouched. A differing existing file is refused
        before any write unless ``force=True`` (or ``tool.force`` is true), so user
        edits survive a direct service call as well as the CLI's existing-file check.
        The optional keyword is a convenience for direct callers; the port remains
        compatible with implementations that only accept ``write(tool)``.
        """
        overwrite = tool.force if force is None else force
        pending: list[tuple[Path, str]] = []
        for relative, text in tool.files.items():
            path = tool.root / relative
            if path.exists():
                if path.is_dir():
                    raise self._conflict_type(f"{path} is a directory")
                try:
                    current = path.read_bytes()
                except OSError as exc:
                    raise self._conflict_type(f"{path} cannot be read", hint="pass --force to overwrite it") from exc
                if current == text.encode("utf-8"):
                    continue
                if not overwrite:
                    raise self._conflict_type(f"{path} has different content", hint="pass --force to overwrite it")
            pending.append((path, text))
        written: list[Path] = []
        for path, text in pending:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text.encode("utf-8"))
            written.append(path)
        return written
