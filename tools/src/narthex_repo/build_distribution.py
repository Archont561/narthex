"""Build a Python distribution from its runtime source and required metadata only.

Setuptools' default sdist file list adds ``tests/test*.py`` when those files are
present. Stage the package into a temporary, source-only project before invoking
``build`` so release sdists contain ``src/`` and the metadata needed to build/install
it, but no repository tests, docs, scenarios, or backlog.

The build is **not isolated**: ``maturin`` is named in ``pixi.toml``'s ``py``
feature, so it arrives through ``pixi.lock`` and Isolock verifies it like every
other artifact of the closure. Build isolation would ignore both and fetch
whatever the backend requires from PyPI at build time -- an input no lock in this
repository names, which is exactly what TASK-41 asked to close. A missing backend
is a missing profile, and :func:`_require_backend` says so instead of reaching
out.
"""

from __future__ import annotations

import argparse
import importlib.util
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PACKAGES = {
    "narthex": ROOT / "packages" / "narthex",
    "narthex-tools": ROOT / "packages" / "narthex-tools",
}
PROJECT_FILES = ("pyproject.toml", "README.md", "LICENSE")
IGNORE = shutil.ignore_patterns("__pycache__", "*.py[cod]", "*.egg-info", "target")


def _stage_native(destination: Path) -> None:
    """Stage the private Rust workspace needed to build the runtime wheel.

    ``narthex-py`` stays unpublished on crates.io, but its source is an input
    to the Python distribution. The staged workspace contains only the two
    crates maturin needs; the repository's executable examples are not release
    inputs and must not make an sdist unbuildable on its own.
    """
    for crate in ("narthex-core", "narthex-py"):
        shutil.copytree(ROOT / "crates" / crate, destination / "crates" / crate, ignore=IGNORE)
    for filename in ("Cargo.toml", "Cargo.lock"):
        shutil.copy2(ROOT / filename, destination / filename)

    workspace = destination / "Cargo.toml"
    text = workspace.read_text(encoding="utf-8")
    original = 'members = ["crates/*", "examples/conformance", "examples/invoice-rs"]'
    replacement = 'members = ["crates/narthex-core", "crates/narthex-py"]'
    if original not in text:
        raise ValueError("the Rust workspace member list changed; update the native release staging")
    workspace.write_text(text.replace(original, replacement), encoding="utf-8")

    manifest = destination / "pyproject.toml"
    text = manifest.read_text(encoding="utf-8")
    original = 'manifest-path = "../../crates/narthex-py/Cargo.toml"'
    replacement = 'manifest-path = "crates/narthex-py/Cargo.toml"'
    if original not in text:
        raise ValueError("the runtime maturin manifest path changed; update the native release staging")
    manifest.write_text(text.replace(original, replacement), encoding="utf-8")


def stage_package(source: Path, destination: Path) -> None:
    """Copy only the import source and required build/metadata files into a clean tree."""
    shutil.copytree(source / "src", destination / "src", ignore=IGNORE)
    for filename in PROJECT_FILES:
        path = source / filename
        if not path.is_file():
            raise FileNotFoundError(f"required distribution input is missing: {path}")
        shutil.copy2(path, destination / filename)
    if source == PACKAGES["narthex"]:
        _stage_native(destination)


def _require_backend() -> None:
    """Refuse to build when the backend is not in this environment.

    ``--no-isolation`` makes the backend an input of the environment rather than
    a download, so its absence is a statement about the profile, not an
    unexplained ``ModuleNotFoundError`` from ``pyproject_hooks``.
    """
    if importlib.util.find_spec("maturin") is not None:
        return
    raise SystemExit(
        "maturin is not in this environment. Restore the profile that carries it:\n"
        "  isolock fetch --profile dev && isolock sync --profile dev --locked --offline\n"
        "  . .isolock/activate/dev-linux-64\n"
        "or run the build through Pixi: pixi run --locked -e py ...",
    )


def build_distribution(distribution: str, output_dir: Path, *, sdist_only: bool = False) -> None:
    """Build a wheel and sdist (or just the sdist) from a source-only staging tree."""
    _require_backend()
    try:
        source = PACKAGES[distribution]
    except KeyError as exc:
        raise ValueError(f"unknown distribution {distribution!r}; choose from {', '.join(PACKAGES)}") from exc

    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f"{distribution}-source-") as temporary:
        staged = Path(temporary) / distribution
        stage_package(source, staged)
        command = [sys.executable, "-m", "build", "--no-isolation"]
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
