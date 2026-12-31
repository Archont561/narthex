"""Narthex-facing providers and dependency factories for the command edge.

This is the composition boundary between the runtime and the pure adapters,
services, domain model, and contracts.  Commands never import those lower
layers directly.
"""

from __future__ import annotations

import json
import shlex
from typing import TYPE_CHECKING, Any, cast

from narthex.core import serialize
from narthex.core.errors import Conflict, NarthexError, StartupError, UsageError
from narthex.core.problems import Problem
from narthex.settings import Settings
from narthex.templating.environment import render
from narthex_tools import __version__
from narthex_tools.adapters import analysis, diagnostics, linting, load
from narthex_tools.adapters import clientgen as _clientgen
from narthex_tools.adapters.scaffold import Scaffold as _Scaffold

# Dependency factories are reflected at runtime, so these annotation names must
# remain importable even though their only uses are annotations.
from narthex_tools.context import AppContext  # noqa: TC001
from narthex_tools.contracts.ports import (  # noqa: TC001
    ClientGeneratorPort,
    OpencliPort,
    ProjectLoaderPort,
    ScaffoldPort,
    ToolchainPort,
)
from narthex_tools.contracts.records import Report, ToolConflict, ToolError
from narthex_tools.services import manifest, opencli, reference

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from narthex.app import App
    from narthex.runtime.ports import Host


def _public_error(exc: ToolError) -> NarthexError:
    """Translate an internal failure without leaking the internal type or its chain."""
    error_type = Conflict if isinstance(exc, ToolConflict) else NarthexError
    return error_type(str(exc), hint=exc.hint)


def _public_cause(exc: ToolError) -> BaseException | None:
    """The original public cause, skipping any framework-independent wrappers."""
    cause = exc.__cause__
    while isinstance(cause, ToolError):
        cause = cause.__cause__
    return cause


class Toolchain:
    """Load, describe, check, and run an application target."""

    def load(self, target: str, *, path: Path) -> App[Any]:
        """Load the target and translate internal failures to the public error type."""
        try:
            return cast("App[Any]", load.load_app(target, path=path))
        except ToolError as exc:
            error, cause = _public_error(exc), _public_cause(exc)
        # Raise outside the except suite so ToolError is not retained as context.
        raise error from cause

    def document(self, target: str, *, path: Path, source: bool = False, strict: bool = False) -> dict[str, Any]:
        """Serialize a loadable app, rejecting a tree that produced no commands."""
        document = self.load(target, path=path).document(base=path, source=source, strict=strict)
        if not document.get("commands") and not document.get("apps"):
            raise StartupError.of([Problem.from_ir(item) for item in document["problems"]])
        return document

    def check(self, target: str, *, path: Path) -> Report:
        """Lint the app and add its project, settings, layout, and manifest findings."""
        context = diagnostics.load_context(target, path)
        if context.findings:
            return Report(app=context.name, findings=list(context.findings))
        try:
            app = self.load(target, path=path)
        except NarthexError:
            # A target that does not exist must retain its import error.  Only
            # a declared project may use its missing-layout report as the more
            # useful diagnosis when its entry point cannot be loaded.
            if context.project is None:
                raise
            missing = [item for item in diagnostics.layout_findings(context, app_name=context.name) if item.rule == "layout-missing"]
            if missing:
                return Report(app=context.name, findings=missing)
            raise
        if context.project is None:
            context = diagnostics.infer_context(context, app_name=app.name, target=target)
        settings = getattr(app, "settings", None)
        if settings is not None and not isinstance(settings, Settings):
            report = Report(app=app.name)
            report.findings.extend(diagnostics.check_findings(app, context, settings_type=Settings))
            return report
        report = linting.lint_app(app, base=path, startup_error=StartupError)
        stale = linting.stale_manifest(app, base=path, startup_error=StartupError)
        if stale is not None:
            report.findings.append(stale)
        for finding in diagnostics.check_findings(app, context, settings_type=Settings):
            if finding.rule == "settings" and any(item.message == finding.message for item in report.findings):
                continue
            report.findings.append(finding)
        return report

    def target_diagnostics(self, target: str, *, path: Path) -> list[dict[str, str]]:
        """Report the target, settings model, and optional local configuration."""
        context = diagnostics.load_context(target, path)
        if context.findings:
            return diagnostics.invalid_target_rows(target, context)
        app = self.load(target, path=path)
        if context.project is None:
            context = diagnostics.infer_context(context, app_name=app.name, target=target)
        return diagnostics.target_rows(target, app, context, settings_type=Settings, settings_factory=Settings)

    def paths(self, target: str, *, path: Path) -> list[str]:
        """Return every command path of the app as it is typed."""
        document = self.document(target, path=path)
        return [" ".join(item) for item, _ in serialize.walk(document, (str(document["name"]),))]

    def ir(self, target: str, *, path: Path, strict: bool = False) -> str:
        """Return the app IR as indented JSON."""
        return json.dumps(self.document(target, path=path, strict=strict), indent=2, ensure_ascii=False)

    def manifest(self, target: str, *, path: Path, strict: bool = False) -> str:
        """Return the app manifest in its stored representation."""
        return manifest.write_manifest(self.document(target, path=path, strict=strict))

    def drift(self, target: str, *, path: Path) -> str | None:
        """Describe a stale manifest, or return ``None`` when none exists."""
        written = path / manifest.MANIFEST
        if not written.is_file():
            return None
        return manifest.difference(written.read_text(encoding="utf-8"), self.document(target, path=path))

    async def run(self, target: str, args: str | None, *, path: Path, host: Host, env: Mapping[str, str], cwd: Path) -> int:
        """Run one command line on the supplied host streams."""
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
        """Return the document consumed by the IR commands."""
        return self.document(target, path=path)

    def routes(self, target: str, *, path: Path) -> list[dict[str, Any]]:
        """Return one route record per command."""
        return analysis.route_records(self.document(target, path=path))

    def dependencies(self, target: str, *, path: Path) -> list[dict[str, Any]]:
        """Return the app dependency graph."""
        return analysis.dependency_records(self.document(target, path=path))

    def reference(self, target: str, *, path: Path) -> str:
        """Render the Markdown reference from the app IR."""
        return reference.reference(self.document(target, path=path))

    def explain(self, target: str, *, path: Path, words: list[str]) -> dict[str, Any]:
        """Explain the command and values that a command line would resolve."""
        import narthex_native

        from narthex.runtime.native import HostAdapter

        app = self.load(target, path=path)
        # Use one loaded app for both the live declarations and the IR. Loading
        # twice can give the transport a different function identity from the
        # document it annotates.
        document = app.document(base=path)
        if not document.get("commands") and not document.get("apps"):
            raise StartupError.of([Problem.from_ir(item) for item in document["problems"]])
        adapter = HostAdapter.for_inspection(app, words)
        try:
            transported = adapter.transport_document(document)
            answer = json.loads(
                narthex_native.inspect(
                    json.dumps(transported, ensure_ascii=False),
                    list(words),
                    host=narthex_native.PyHost(adapter),
                )
            )
        finally:
            adapter.close()
        if answer.get("outcome") == "refuse":
            error = adapter._exception_of(answer.get("failure"))
            if error is None:
                failure = answer.get("failure") or {}
                error = UsageError(str(failure.get("message") or "the command line was refused"))
            raise error
        path_words = list(answer.get("path") or ())
        node = adapter._nodes.get(tuple(path_words))
        if answer.get("outcome") == "help" or node is None or node.command is None:
            raise NarthexError(f"{' '.join(path_words)!r} is a group; explain one of its commands")
        values = adapter.decode_inspected(answer.get("values") or {})
        return analysis.explain_record(document, path_words, args=" ".join(words), values=values)

    def version(self) -> str:
        """Return the installed framework or tools version."""
        from importlib.metadata import PackageNotFoundError, packages_distributions
        from importlib.metadata import version as installed

        names = ["narthex", *(packages_distributions().get("narthex") or [])]
        for name in dict.fromkeys(names):
            try:
                return installed(name)
            except PackageNotFoundError:
                continue
        return f"{__version__} (not installed)"


class Scaffold(_Scaffold):
    """The scaffold with Narthex templates and public error types injected."""

    def __init__(self, *, overrides: tuple[Path, ...] = ()) -> None:
        super().__init__(overrides=overrides, renderer=render, error_type=NarthexError, conflict_type=Conflict)


class ProjectLoader:
    """Translate static-loading errors at the public provider boundary."""

    def read_project(self, directory: Path) -> Any:
        """Read project metadata and expose failures as public Narthex errors."""
        try:
            return load.read_project(directory)
        except ToolError as exc:
            error, cause = _public_error(exc), _public_cause(exc)
        raise error from cause


class ClientGenerator:
    """Expose the pure generator through the command-facing port."""

    EMITTERS = _clientgen.EMITTERS
    FILENAMES = _clientgen.FILENAMES

    def generate(self, document: dict[str, Any], target: str, *, defs: dict[str, Any] | None = None) -> Any:
        """Generate a client while preserving the public error contract."""
        try:
            return _clientgen.generate(document, target, defs=defs)
        except ToolError as exc:
            error, cause = _public_error(exc), _public_cause(exc)
        raise error from cause


toolchain = Toolchain()
project_loader = ProjectLoader()
client_generator = ClientGenerator()


def get_toolchain_service(ctx: AppContext[Any]) -> ToolchainPort:
    """Provide the toolchain to a command through ``Depends``."""
    return toolchain


def get_scaffold_service(ctx: AppContext[Any]) -> ScaffoldPort:
    """Provide a scaffold using the running app's template overrides."""
    return Scaffold(overrides=tuple(ctx.app.templates))


def get_project_loader_service(ctx: AppContext[Any]) -> ProjectLoaderPort:
    """Provide the static project loader to commands."""
    return project_loader


def get_client_generator_service(ctx: AppContext[Any]) -> ClientGeneratorPort:
    """Provide the command-facing client generator."""
    return client_generator


def get_opencli_service(ctx: AppContext[Any]) -> OpencliPort:
    """Provide the pure OpenCLI projection."""
    return opencli


# Short aliases make dependency-override code readable while the service names
# remain the canonical command dependencies.
get_toolchain = get_toolchain_service
get_scaffold = get_scaffold_service


__all__ = [
    "ClientGenerator",
    "ProjectLoader",
    "Scaffold",
    "Toolchain",
    "get_client_generator_service",
    "get_opencli_service",
    "get_project_loader_service",
    "get_scaffold",
    "get_scaffold_service",
    "get_toolchain",
    "get_toolchain_service",
]
