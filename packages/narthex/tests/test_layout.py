"""The runtime distribution contains its declared layers, and no command-line implementation."""

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "src" / "narthex"
RESOURCE_NAMESPACES = {
    "narthex.agents.templates": PACKAGE / "agents" / "templates",
    "narthex.output.templates": PACKAGE / "output" / "templates",
    "narthex.shell.templates": PACKAGE / "shell" / "templates",
}


def packages_under(root: Path) -> set[str]:
    """Every import package under ``root``, relative to its ``src`` directory."""
    base = root.parent
    return {".".join(path.parent.relative_to(base).parts) for path in root.rglob("__init__.py")}


class TestRuntimeLayout:
    """The runtime's public layers stay separate from the developer CLI."""

    def test_runtime_layers_are_packages(self) -> None:
        for name in ("agents", "core", "output", "runtime", "settings", "shell", "templating"):
            assert (PACKAGE / name / "__init__.py").is_file()
        assert (PACKAGE / "app.py").is_file()
        assert (PACKAGE / "testing.py").is_file()
        assert (PACKAGE / "py.typed").is_file()

    def test_the_command_line_is_not_in_the_runtime_distribution(self) -> None:
        assert not (PACKAGE / "cli").exists()
        assert not (PACKAGE / "__main__.py").exists()

    def test_the_old_homes_are_gone(self) -> None:
        assert not (PACKAGE / "core" / "app.py").exists()
        assert not (PACKAGE / "inputs").exists()

    def test_template_internals_live_in_the_templating_package_without_shims(self) -> None:
        assert (PACKAGE / "templating" / "environment.py").is_file()
        assert (PACKAGE / "templating" / "registry.py").is_file()
        assert not (PACKAGE / "templates.py").exists()
        assert not (PACKAGE / "template_registry.py").exists()


class TestRuntimeDistribution:
    """The wheel declares every runtime package and nothing owned by the CLI."""

    def test_every_runtime_package_and_resource_namespace_is_listed(self) -> None:
        metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        listed = set(metadata["tool"]["setuptools"]["packages"])
        assert packages_under(PACKAGE) | set(RESOURCE_NAMESPACES) == listed
        assert all(path.is_dir() and not (path / "__init__.py").exists() for path in RESOURCE_NAMESPACES.values())
        assert "narthex.cli" not in listed
        assert not any(name.startswith("narthex_tools") for name in listed)

    def test_the_runtime_has_no_console_script(self) -> None:
        metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        assert "scripts" not in metadata["project"]
