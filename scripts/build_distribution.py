"""Build a Python distribution from its runtime source and required metadata only.

Setuptools' default sdist file list adds ``tests/test*.py`` when those files are
present. Stage the package into a temporary, source-only project before invoking
``build`` so release sdists contain ``src/`` and the metadata needed to build/install
it, but no repository tests, docs, scenarios, or backlog.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = {
    "narthex": ROOT / "packages" / "narthex",
    "narthex-tools": ROOT / "packages" / "narthex-tools",
}
PROJECT_FILES = ("pyproject.toml", "README.md", "LICENSE")


def stage_package(source: Path, destination: Path) -> None:
    """Copy only the import source and required build/metadata files into a clean tree."""
    shutil.copytree(source / "src", destination / "src", ignore=shutil.ignore_patterns("__pycache__", "*.py[cod]", "*.egg-info"))
    for filename in PROJECT_FILES:
        path = source / filename
        if not path.is_file():
            raise FileNotFoundError(f"required distribution input is missing: {path}")
        shutil.copy2(path, destination / filename)


def build_distribution(distribution: str, output_dir: Path, *, sdist_only: bool = False) -> None:
    """Build a wheel and sdist (or just the sdist) from a source-only staging tree."""
    try:
        source = PACKAGES[distribution]
    except KeyError as exc:
        raise ValueError(f"unknown distribution {distribution!r}; choose from {', '.join(PACKAGES)}") from exc

    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f"{distribution}-source-") as temporary:
        staged = Path(temporary) / distribution
        stage_package(source, staged)
        command = [sys.executable, "-m", "build"]
        if sdist_only:
            command.append("--sdist")
        command.extend(("--outdir", str(output_dir), str(staged)))
        subprocess.run(command, check=True, cwd=staged)


def main() -> None:
    """Stage and build one package's release artifacts."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("distribution", choices=tuple(PACKAGES))
    parser.add_argument("--outdir", type=Path, help="artifact directory (defaults to the package's dist/)")
    parser.add_argument("--sdist-only", action="store_true", help="build only the source distribution")
    args = parser.parse_args()

    output_dir = args.outdir if args.outdir is not None else PACKAGES[args.distribution] / "dist"
    build_distribution(args.distribution, output_dir, sdist_only=args.sdist_only)


if __name__ == "__main__":
    main()
