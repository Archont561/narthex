"""The split distributions contain their own packages and keep a one-way import boundary."""

import ast
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = ROOT.parent
TOOLS = ROOT / "src" / "narthex_tools"
RUNTIME = PACKAGES / "narthex" / "src" / "narthex"
RUNTIME_RESOURCE_NAMESPACES = {
    "narthex.agents.templates": RUNTIME / "agents" / "templates",
    "narthex.output.templates": RUNTIME / "output" / "templates",
    "narthex.shell.templates": RUNTIME / "shell" / "templates",
}
RESOURCE_NAMESPACES = {
    "narthex_tools.adapters.templates": TOOLS / "adapters" / "templates",
    "narthex_tools.adapters.templates.clientgen": TOOLS / "adapters" / "templates" / "clientgen",
    "narthex_tools.adapters.templates.scaffold": TOOLS / "adapters" / "templates" / "scaffold",
    "narthex_tools.adapters.templates.scaffold.adapters": TOOLS / "adapters" / "templates" / "scaffold" / "adapters",
    "narthex_tools.adapters.templates.scaffold.commands": TOOLS / "adapters" / "templates" / "scaffold" / "commands",
    "narthex_tools.adapters.templates.scaffold.contracts": TOOLS / "adapters" / "templates" / "scaffold" / "contracts",
    "narthex_tools.adapters.templates.scaffold.domain": TOOLS / "adapters" / "templates" / "scaffold" / "domain",
    "narthex_tools.adapters.templates.scaffold.services": TOOLS / "adapters" / "templates" / "scaffold" / "services",
    "narthex_tools.adapters.templates.scaffold.features": TOOLS / "adapters" / "templates" / "scaffold" / "features",
}


def packages_under(root: Path) -> set[str]:
    """Every import package under ``root``, relative to its ``src`` directory."""
    base = root.parent
    return {".".join(path.parent.relative_to(base).parts) for path in root.rglob("__init__.py")}


def is_private(name: str) -> bool:
    """True for a non-dunder name a module keeps to itself."""
    return name.startswith("_") and not (name.startswith("__") and name.endswith("__"))


def private_imports(source: str) -> list[str]:
    """The private names and modules ``source`` imports from either first-party package."""
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ImportFrom):
            if node.level == 0 and not (node.module or "").startswith(("narthex", "narthex_tools")):
                continue
            where = f"from {'.' * node.level}{node.module or ''} import"
            for alias in node.names:
                if is_private(alias.name):
                    found.append(f"{where} {alias.name}")
            for part in (node.module or "").split("."):
                if is_private(part):
                    found.append(f"{where} <{part}>")
        elif isinstance(node, ast.Import):
            for alias in node.names:
                parts = alias.name.split(".")
                if parts[0] in {"narthex", "narthex_tools"} and any(is_private(part) for part in parts[1:]):
                    found.append(f"import {alias.name}")
    return found


class TestImportBoundary:
    """Runtime may be installed alone; it must not import anything from the tools package."""

    def test_runtime_sources_never_import_tools(self) -> None:
        offenders: dict[str, list[str]] = {}
        for path in sorted(RUNTIME.rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            found: list[str] = []
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.level == 0 and (node.module or "").startswith("narthex_tools"):
                    found.append(f"from {node.module} import")
                elif isinstance(node, ast.Import):
                    found.extend(
                        f"import {alias.name}" for alias in node.names if alias.name == "narthex_tools" or alias.name.startswith("narthex_tools.")
                    )
            if found:
                offenders[str(path.relative_to(RUNTIME.parent))] = found
        assert offenders == {}

    def test_modules_do_not_import_private_names_of_either_package(self) -> None:
        offenders: dict[str, list[str]] = {}
        for root in (RUNTIME, TOOLS):
            for path in sorted(root.rglob("*.py")):
                imports = private_imports(path.read_text(encoding="utf-8"))
                if imports:
                    offenders[str(path.relative_to(path.parents[1]))] = imports
        assert offenders == {}


class TestFlattenedCommandGroups:
    """One explicit handler per file; the loader flattens every group into the root app."""

    def test_each_command_file_declares_one_group_and_handler(self) -> None:
        directory = TOOLS / "commands"
        modules = sorted(path for path in directory.glob("*.py") if path.name != "__init__.py")
        expected = {
            "add",
            "check",
            "clients",
            "commands",
            "deps",
            "docs",
            "doctor",
            "explain",
            "ir",
            "manifest",
            "new",
            "routes",
            "run",
            "test",
            "version",
        }
        assert {path.stem for path in modules} == expected

        offenders: dict[str, str] = {}
        for path in modules:
            source = path.read_text(encoding="utf-8")
            if source.count("CommandGroup(") != 1 or f'CommandGroup("{path.stem}")' not in source:
                offenders[path.name] = "expected one group named after the command module"
            if source.count("@group.cmd(") != 1 or f'@group.cmd("{path.stem}"' not in source:
                offenders[path.name] = "expected one explicit command registration"
            if f"def handle_{path.stem}(" not in source:
                offenders[path.name] = "expected the handler beside the command declaration"
            if "narthex_tools.handlers" in source:
                offenders[path.name] = "command handler still lives in a separate module"
        assert offenders == {}
        assert not (TOOLS / "handlers").exists()

    def test_commands_loader_imports_and_flattens_each_group(self) -> None:
        modules = {path.stem for path in (TOOLS / "commands").glob("*.py") if path.name != "__init__.py"}
        source = (TOOLS / "commands" / "__init__.py").read_text(encoding="utf-8")
        assert all(f"commands.{name} import group as {name}" in source for name in modules)
        assert source.count("app.include(") == 1
        assert "app.include(command_group, flatten=True)" in source


class TestCliSupportLayout:
    """The composition root and lower layers live at the package root."""

    def test_contracts_services_and_adapters_are_grouped(self) -> None:
        contracts = TOOLS / "contracts"
        services = TOOLS / "services"
        adapters = TOOLS / "adapters"
        assert {path.stem for path in contracts.glob("*.py")} == {"__init__", "ports", "records"}
        assert {path.stem for path in services.glob("*.py")} == {"__init__", "ir", "linter", "manifest", "opencli", "reference"}
        assert {"analysis", "diagnostics", "linting", "load", "scaffold", "template"}.issubset({path.stem for path in adapters.glob("*.py")})
        assert (TOOLS / "app.py").is_file()
        assert (TOOLS / "renderers.py").is_file()
        assert (TOOLS / "codecs.py").is_file()
        assert not (adapters / "renderers.py").exists()
        assert not (adapters / "codecs.py").exists()
        assert (TOOLS / "providers.py").is_file()
        assert (TOOLS / "context.py").is_file()
        assert (TOOLS / "settings.py").is_file()
        assert not (TOOLS / "cli").exists()


class TestDistributionLayout:
    """Both setuptools package lists match their sources and the CLI owns its entry point."""

    def test_runtime_distribution_lists_only_runtime_packages(self) -> None:
        runtime_root = PACKAGES / "narthex"
        metadata = tomllib.loads((runtime_root / "pyproject.toml").read_text(encoding="utf-8"))
        listed = set(metadata["tool"]["setuptools"]["packages"])
        assert packages_under(RUNTIME) | set(RUNTIME_RESOURCE_NAMESPACES) == listed
        assert all(path.is_dir() and not (path / "__init__.py").exists() for path in RUNTIME_RESOURCE_NAMESPACES.values())
        assert not any(name.startswith("narthex_tools") for name in listed)
        assert "scripts" not in metadata["project"]

    def test_tools_distribution_lists_every_package_and_entry_point(self) -> None:
        metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        listed = set(metadata["tool"]["setuptools"]["packages"])
        assert packages_under(TOOLS) | set(RESOURCE_NAMESPACES) == listed
        assert all(path.is_dir() and not (path / "__init__.py").exists() for path in RESOURCE_NAMESPACES.values())
        assert not any(name == "narthex" or name.startswith("narthex.") for name in listed)
        script = metadata["project"]["scripts"]["narthex"]
        module, _, attribute = script.partition(":")
        assert module == "narthex_tools.app"
        assert attribute == "main"
        assert (TOOLS / "__main__.py").is_file()
