"""Narthex developer-tools distribution: the CLI, scaffolds, and client generators."""

import tomllib as _tomllib
from importlib.metadata import PackageNotFoundError as _PackageNotFoundError
from importlib.metadata import version as _distribution_version
from pathlib import Path as _Path


def _load_version() -> str:
    """Read the distribution version from this package's manifest or installed metadata."""
    pyproject = _Path(__file__).resolve().parents[2] / "pyproject.toml"
    if pyproject.is_file():
        with pyproject.open("rb") as stream:
            metadata = _tomllib.load(stream)
        project = metadata.get("project")
        if isinstance(project, dict) and project.get("name") == "narthex-tools":
            version = project.get("version")
            if isinstance(version, str) and version:
                return version
            raise RuntimeError("packages/narthex-tools/pyproject.toml has no static project.version")

    try:
        return _distribution_version("narthex-tools")
    except _PackageNotFoundError as exc:
        raise RuntimeError("cannot determine narthex-tools version from pyproject.toml or installed metadata") from exc


__version__ = _load_version()
del _load_version

__all__ = ["__version__"]
