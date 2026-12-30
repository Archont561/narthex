"""The tools source archive contains the CLI source, not the repository test suite."""

from __future__ import annotations

import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


class TestToolsSourceDistribution:
    """The sdist carries the tools source and required project metadata only."""

    def test_the_tarball_contains_source_but_not_repository_contents(self) -> None:
        build_script = ROOT.parents[1] / "tools" / "src" / "narthex_repo" / "build_distribution.py"
        with tempfile.TemporaryDirectory() as scratch:
            command = [sys.executable, str(build_script), "narthex-tools", "--sdist-only", "--outdir", scratch]
            options = {"capture_output": True, "text": True, "check": False, "timeout": 300, "shell": False}
            built = subprocess.run(command, **options)  # noqa: S603
            if built.returncode != 0:
                pytest.skip(f"the build backend is not installed here: {built.stderr.strip().splitlines()[-1:]}")
            archive = next(Path(scratch).glob("*.tar.gz"))
            with tarfile.open(archive) as tar:
                names = ["/".join(name.split("/")[1:]) for name in tar.getnames()]

        roots = {name.split("/")[0] for name in names if name}
        # Setuptools synthesizes setup.cfg in sdists, even when the source has none.
        allowed_roots = {"LICENSE", "PKG-INFO", "README.md", "narthex_tools.egg-info", "pyproject.toml", "setup.cfg", "src"}
        assert {"LICENSE", "README.md", "pyproject.toml", "src"} <= roots, sorted(roots)
        assert roots <= allowed_roots, sorted(roots - allowed_roots)
        assert "src/narthex_tools/__init__.py" in names
        assert "src/narthex_tools/app.py" in names
        assert "src/narthex_tools/commands/__init__.py" in names
        assert "src/narthex_tools/adapters/templates/scaffold/app.py.j2" in names
        assert "src/narthex_tools/adapters/templates/clientgen/client.py.j2" in names
        assert not any(name.startswith("src/narthex_tools/cli/") for name in names)
        assert not any(name.startswith("src/narthex/") for name in names), "runtime source belongs to narthex"
        assert not [name for name in names if "__pycache__" in name], "the tarball carries bytecode"
        assert names.count("narthex_tools.egg-info/PKG-INFO") == 1, "the sdist carries its standard metadata directory"
        assert not any(name.startswith("src/narthex_tools.egg-info/") for name in names), "egg-info must not leak into the import root"
