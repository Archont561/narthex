"""The toolchain behind the ``narthex`` commands: the app a target names, loaded, described, checked and run.

Every command that works on another app takes it as ``Depends(get_toolchain)``.
Replace it for one test with
``app.dependency_overrides[get_toolchain] = lambda: FakeToolchain()``.
"""

from __future__ import annotations

import json
import shlex
from typing import TYPE_CHECKING, Any

from narthex.core import serialize
from narthex.core.errors import NarthexError, StartupError
from narthex.core.problems import Problem
from narthex.runtime.argv import parsing
from narthex.runtime.context import AppContext  # noqa: TC001  # get_toolchain is a reflected dependency
from narthex.settings import Settings
from narthex_tools.cli.contracts.models import Report
from narthex_tools.cli.contracts.ports import ToolchainPort  # noqa: TC001  # get_toolchain is a reflected dependency
from narthex_tools.cli.services import analysis, diagnostics, linter, manifest, reference
from narthex_tools.cli.services.load import load_app

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from narthex.app import App
    from narthex.runtime.ports import Host

TARGET_HELP = "The app: module:attribute, a module with one App, or a project directory"
PATH_HELP = "The directory to import it from"


class Toolchain:
    """What ``narthex`` works on: the app a target names, and what the serializer and the linter say about it."""

    def load(self, target: str, *, path: Path) -> App[Any]:
        """The app ``target`` names, imported from the project under ``path``."""
        return load_app(target, path=path)

    def document(self, target: str, *, path: Path, source: bool = False, strict: bool = False) -> dict[str, Any]:
        """What the serializer writes for the app; one that does not build is a startup failure here."""
        document = self.load(target, path=path).document(base=path, source=source, strict=strict)
        # Only a problem that stopped the tree from building is a failure here. A
        # type the schema collector could not describe is a finding the document
        # carries: `schemas.collect` has already left it out of `$defs`, and
        # refusing the document would also throw away the definitions that worked.
        if not document.get("commands") and not document.get("apps"):
            raise StartupError.of([Problem.from_ir(item) for item in document["problems"]])
        return document

    def check(self, target: str, *, path: Path) -> Report:
        """Every problem in the app, its settings, its project layout, and its manifest.

        An app that does not build is reported the way the engine reports it, as
        findings. A ``narthex.json`` under ``path`` that the code has moved past
        is rule C001, which needs the directory and so is asked here rather than
        by a shape rule. Project and settings findings follow the existing lint
        and manifest findings.
        """
        context = diagnostics.load_context(target, path)
        if context.findings:
            return Report(app=context.name, findings=list(context.findings))
        try:
            app = self.load(target, path=path)
        except NarthexError:
            # A missing package initializer can prevent discovery itself. Keep
            # the established import error unless a declared missing file is
            # available to explain it as a project-layout finding.
            missing = [item for item in diagnostics.layout_findings(context, app_name=context.name) if item.rule == "layout-missing"]
            if missing:
                return Report(app=context.name, findings=missing)
            raise
        settings = getattr(app, "settings", None)
        if settings is not None and not isinstance(settings, Settings):
            # The runtime tree builder expects a Settings service. Report a bad
            # declaration here instead of leaking its AttributeError; project
            # layout findings are still useful in the same report.
            report = Report(app=app.name)
            report.findings.extend(diagnostics.check_findings(app, context))
            return report
        report = linter.lint_app(app, base=path)
        stale = linter.stale_manifest(app, base=path)
        if stale is not None:
            report.findings.append(stale)
        for finding in diagnostics.check_findings(app, context):
            # App.tree() already reports runtime settings problems as declaration
            # problems. Keep that established rule and location, and add the
            # project-aware settings findings only when they are new information.
            if finding.rule == "settings" and any(item.message == finding.message for item in report.findings):
                continue
            report.findings.append(finding)
        return report

    def target_diagnostics(self, target: str, *, path: Path) -> list[dict[str, str]]:
        """The target, settings model, and local config file of an app."""
        context = diagnostics.load_context(target, path)
        if context.findings:
            return diagnostics.invalid_target_rows(target, context)
        app = self.load(target, path=path)
        return diagnostics.target_rows(target, app, context)

    def paths(self, target: str, *, path: Path) -> list[str]:
        """Every command path of the app, as it is typed."""
        document = self.document(target, path=path)
        return [" ".join(item) for item, _ in serialize.walk(document, (str(document["name"]),))]

    def ir(self, target: str, *, path: Path, strict: bool = False) -> str:
        """What the serializer writes for the app, as indented JSON."""
        return json.dumps(self.document(target, path=path, strict=strict), indent=2, ensure_ascii=False)

    def manifest(self, target: str, *, path: Path, strict: bool = False) -> str:
        """The manifest text of the app: the same document, as the file holds it."""
        return manifest.write_manifest(self.document(target, path=path, strict=strict))

    def drift(self, target: str, *, path: Path) -> str | None:
        """What is stale between ``narthex.json`` under ``path`` and the app; ``None`` when nothing is.

        A project with no manifest is not in drift: a manifest is written when it
        is asked for (``narthex manifest``) or by a build, not on every run. The
        check reports a *file that no longer matches*, which is C001.
        """
        written = path / manifest.MANIFEST
        if not written.is_file():
            return None
        return manifest.difference(written.read_text(encoding="utf-8"), self.document(target, path=path))

    async def run(self, target: str, args: str | None, *, path: Path, host: Host, env: Mapping[str, str], cwd: Path) -> int:
        """Run one command line of the app on the host's streams and return its exit code.

        ``args`` is one string, split the way a shell would split it; without it the app's help is shown.
        """
        streams = getattr(host, "streams", None)
        if streams is None:
            raise NarthexError("run needs the CLI host")
        stdin, stdout, stderr = streams
        code, _ = await self.load(target, path=path).ainvoke(
            shlex.split(args) if args else [],
            stdout=stdout,
            stderr=stderr,
            stdin=stdin,
            env=env,
            cwd=cwd,
            interactive=host.interactive,
        )
        return code

    def data(self, target: str, *, path: Path) -> dict[str, Any]:
        """The document the IR commands read: everything ``ir`` writes, parsed once."""
        return self.document(target, path=path)

    def routes(self, target: str, *, path: Path) -> list[dict[str, Any]]:
        """Every command as a record: its path, the flags it takes, and where it is defined."""
        return analysis.route_records(self.document(target, path=path))

    def dependencies(self, target: str, *, path: Path) -> list[dict[str, Any]]:
        """Every dependency a command asks for, by the name it is provided under and who asks for it."""
        return analysis.dependency_records(self.document(target, path=path))

    def reference(self, target: str, *, path: Path) -> str:
        """The Markdown reference of the app, rendered from its IR: one section per command."""
        return reference.reference(self.document(target, path=path))

    def explain(self, target: str, *, path: Path, words: list[str]) -> dict[str, Any]:
        """What a run of ``words`` would do: the command it reaches and the values it would resolve.

        The line is resolved by the same walk the engine uses, so a word that names
        no command and a flag that names no option fail here exactly as they fail
        at run time. The values are the converted ones the handler would receive;
        ``--dry`` says so and stops, which is the difference from ``narthex run``.
        """
        app = self.load(target, path=path)
        document = self.document(target, path=path)
        resolved = parsing.resolve(app.tree(), words)
        node = resolved.node
        if node.command is None:
            raise NarthexError(f"{' '.join(node.path)!r} is a group; explain one of its commands")
        parsed = parsing.parse(node.command, resolved.tokens)
        return analysis.explain_record(document, node.path, args=" ".join(words), values=parsed.values)

    def version(self) -> str:
        """The installed version of narthex, or the version of the package it is imported from."""
        from importlib.metadata import PackageNotFoundError, packages_distributions
        from importlib.metadata import version as installed

        from narthex_tools import __version__

        names = ["narthex", *(packages_distributions().get("narthex") or [])]
        for name in dict.fromkeys(names):
            try:
                return installed(name)
            except PackageNotFoundError:
                continue
        return f"{__version__} (not installed)"


#: The toolchain of the ``narthex`` app.
toolchain = Toolchain()


def get_toolchain(ctx: AppContext[Any]) -> ToolchainPort:
    """The toolchain of the running ``narthex``: what ``Depends(get_toolchain)`` provides."""
    return toolchain
