"""Validate, install, and smoke-test the four distributions built for a release.

The release scope is explicitly **Linux-only**: the publish workflow builds and
smoke-tests on a single ``ubuntu-26.04`` runner, producing one wheel and one
sdist per distribution (four artifacts total). This module enforces that scope
and does not attempt to validate a multi-platform matrix.

The smoke test is **hermetic**: each wheel and sdist pair is installed into a
clean virtual environment created without ``--system-site-packages``, so no
package is inherited from the outer Pixi environment.

``--suite`` adds task-41's fourth criterion on top of the smoke test: the
package's own test suite runs inside a virtual environment that holds only the
installed wheels, so what passes is the artifact and not the checkout. A handful
of modules inspect the source tree by path, which is why the checkout still has to
be there -- but nothing they assert about imports can come from it. Dependencies are
resolved normally (``--no-deps`` is not used), and the sdist rebuild relies on
PEP 517 build isolation to provision its build backend -- Maturin for the
runtime, setuptools for the tools -- from the declared ``[build-system]
requires`` rather than from an ambient backend the locked Pixi environment does
not declare.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import zipfile
from email.parser import Parser
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from packaging.utils import canonicalize_name, parse_sdist_filename, parse_wheel_filename
from packaging.version import Version

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from narthex_repo._lib import release as release_metadata  # noqa: E402

if TYPE_CHECKING:
    from collections.abc import Mapping

ROOT = Path(__file__).resolve().parents[3]

#: The release is built and smoke-tested on a single Linux runner; this is the
#: one platform the publish workflow produces artifacts for.
_RELEASE_PLATFORM = "linux"


def _check_release_platform(root: Path = ROOT) -> None:
    """Require the release artifacts to be built for the Linux-only scope.

    The publish workflow builds and smoke-tests on ``ubuntu-26.04`` only, so
    the artifact set is one wheel and one sdist per distribution. This guard
    turns an accidental multi-platform build into a clear failure instead of a
    silently wrong four-file inspection.
    """
    platform_text = (root / "pixi.toml").read_text(encoding="utf-8")
    if "linux-64" not in platform_text:
        raise DistributionArtifactError(f"the release scope is Linux-only ({_RELEASE_PLATFORM}); pixi.toml must list linux-64 in its platforms")


class DistributionArtifactError(ValueError):
    """A release artifact is missing, malformed, or cannot be installed safely."""


#: The distribution whose wheel carries the native extension.
NATIVE_DISTRIBUTION = "narthex"


def _require_abi3_runtime_wheel(artifacts: Mapping[str, Mapping[str, Path]]) -> None:
    """Require the runtime wheel to be abi3 (task-41 AC#1).

    ``crates/narthex-py`` pins ``pyo3``'s ``abi3-py311`` feature, so maturin
    emits one wheel that installs on 3.11 and every later interpreter. The
    feature is a Cargo declaration; this is the assertion that the artifact
    built from it carries the tag the matrix depends on -- one wheel per
    platform and architecture instead of one per interpreter.
    """
    wheel = artifacts[NATIVE_DISTRIBUTION]["wheel"]
    _, _, _, tags = parse_wheel_filename(wheel.name)
    if not any(tag.abi == "abi3" for tag in tags):
        raise DistributionArtifactError(
            f"{wheel.name} is not an abi3 wheel; keep pyo3's abi3-py311 feature in crates/narthex-py/Cargo.toml",
        )


def _read_metadata(raw: bytes, artifact: Path) -> tuple[str, Version]:
    """Parse a Core Metadata document and return its normalized identity."""
    try:
        metadata = Parser().parsestr(raw.decode("utf-8"))
        name = metadata.get("Name")
        version_text = metadata.get("Version")
        if not name or not version_text:
            raise DistributionArtifactError(f"{artifact.name} has incomplete package metadata")
        return str(canonicalize_name(name)), Version(version_text)
    except (UnicodeDecodeError, ValueError) as exc:
        if isinstance(exc, DistributionArtifactError):
            raise
        raise DistributionArtifactError(f"{artifact.name} has invalid package metadata: {exc}") from exc


def _wheel_metadata(path: Path) -> tuple[str, Version]:
    """Read the one METADATA record in a wheel without extracting its contents."""
    try:
        with zipfile.ZipFile(path) as wheel:
            metadata_files = [name for name in wheel.namelist() if name.endswith(".dist-info/METADATA") and len(PurePosixPath(name).parts) == 2]
            if len(metadata_files) != 1:
                raise DistributionArtifactError(f"{path.name} must contain exactly one top-level .dist-info/METADATA file")
            return _read_metadata(wheel.read(metadata_files[0]), path)
    except (OSError, zipfile.BadZipFile) as exc:
        raise DistributionArtifactError(f"cannot read wheel {path.name}: {exc}") from exc


def _sdist_metadata(path: Path) -> tuple[str, Version]:
    """Read and cross-check the PKG-INFO and PEP 621 manifest in an sdist."""
    try:
        with tarfile.open(path, mode="r:gz") as source:
            members = [member for member in source.getmembers() if member.isfile()]
            roots = {PurePosixPath(member.name).parts[0] for member in members if PurePosixPath(member.name).parts}
            if len(roots) != 1:
                raise DistributionArtifactError(f"{path.name} must contain exactly one top-level source directory")
            root = next(iter(roots))
            pkg_info_members = [member for member in members if PurePosixPath(member.name).parts == (root, "PKG-INFO")]
            project_members = [member for member in members if PurePosixPath(member.name).parts == (root, "pyproject.toml")]
            if len(pkg_info_members) != 1 or len(project_members) != 1:
                raise DistributionArtifactError(f"{path.name} must contain one top-level PKG-INFO and pyproject.toml")

            pkg_info_stream = source.extractfile(pkg_info_members[0])
            project_stream = source.extractfile(project_members[0])
            if pkg_info_stream is None or project_stream is None:
                raise DistributionArtifactError(f"{path.name} contains unreadable package metadata")
            metadata_identity = _read_metadata(pkg_info_stream.read(), path)
            try:
                project_document = tomllib.loads(project_stream.read().decode("utf-8"))
            except (UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
                raise DistributionArtifactError(f"{path.name} contains an invalid pyproject.toml: {exc}") from exc
    except (OSError, tarfile.TarError) as exc:
        raise DistributionArtifactError(f"cannot read sdist {path.name}: {exc}") from exc

    project = project_document.get("project")
    if not isinstance(project, dict):
        raise DistributionArtifactError(f"{path.name} has no PEP 621 [project] table")
    project_name = project.get("name")
    project_version = project.get("version")
    if not isinstance(project_name, str) or not isinstance(project_version, str):
        raise DistributionArtifactError(f"{path.name} must declare a static project.name and project.version")
    try:
        project_identity = str(canonicalize_name(project_name)), Version(project_version)
    except ValueError as exc:
        raise DistributionArtifactError(f"{path.name} has invalid PEP 621 project metadata: {exc}") from exc
    if project_identity != metadata_identity:
        raise DistributionArtifactError(f"{path.name} PEP 621 metadata {project_identity!r} disagrees with PKG-INFO {metadata_identity!r}")
    return metadata_identity


def inspect_artifacts(dist_dir: Path, root: Path = ROOT) -> dict[str, dict[str, Path]]:
    """Require one correctly-versioned wheel and sdist for each release unit.

    The release scope is Linux-only (see ``_check_release_platform``), so the
    artifact set is exactly four files: one wheel and one sdist for each of the
    two distributions. A multi-platform matrix would produce more.
    """
    versions = release_metadata.read_release_versions(root)
    if not dist_dir.is_dir():
        raise DistributionArtifactError(f"distribution directory does not exist: {dist_dir}")

    entries = sorted(dist_dir.iterdir(), key=lambda path: path.name)
    if len(entries) != 4 or any(not entry.is_file() for entry in entries):
        names = ", ".join(entry.name for entry in entries) or "(empty)"
        raise DistributionArtifactError(f"expected exactly four distribution files in {dist_dir}; found: {names}")

    artifacts: dict[str, dict[str, Path]] = {distribution: {} for distribution in release_metadata.DISTRIBUTIONS}
    expected_versions = {distribution: Version(version) for distribution, version in versions.items()}
    for path in entries:
        name: str
        try:
            if path.name.endswith(".whl"):
                wheel_name, version, _, _ = parse_wheel_filename(path.name)
                name = str(wheel_name)
                kind = "wheel"
                metadata_identity = _wheel_metadata(path)
            elif path.name.endswith(".tar.gz"):
                sdist_name, version = parse_sdist_filename(path.name)
                name = str(sdist_name)
                kind = "sdist"
                metadata_identity = _sdist_metadata(path)
            else:
                raise DistributionArtifactError(f"unexpected release artifact {path.name!r}")
        except (ValueError, OSError) as exc:
            if isinstance(exc, DistributionArtifactError):
                raise
            raise DistributionArtifactError(f"invalid artifact filename {path.name!r}: {exc}") from exc

        distribution = str(canonicalize_name(name))
        if distribution not in artifacts:
            raise DistributionArtifactError(f"unexpected distribution {distribution!r} in {path.name}")
        if version != expected_versions[distribution]:
            raise DistributionArtifactError(f"{path.name} is version {version}, expected {expected_versions[distribution]}")
        if metadata_identity != (distribution, expected_versions[distribution]):
            raise DistributionArtifactError(
                f"{path.name} filename identity {(distribution, version)!r} disagrees with embedded metadata {metadata_identity!r}"
            )
        if kind in artifacts[distribution]:
            raise DistributionArtifactError(f"duplicate {kind} for {distribution}: {path.name}")
        artifacts[distribution][kind] = path

    for distribution, formats in artifacts.items():
        if set(formats) != {"wheel", "sdist"}:
            missing = ", ".join(sorted({"wheel", "sdist"} - set(formats))) or "none"
            raise DistributionArtifactError(f"{distribution} is missing required artifact format(s): {missing}")

    _require_abi3_runtime_wheel(artifacts)

    return artifacts


def _clean_environment() -> dict[str, str]:
    """Keep the smoke test from importing the checkout through Pixi's PYTHONPATH."""
    environment = os.environ.copy()
    for variable in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV"):
        environment.pop(variable, None)
    environment["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
    return environment


def _run(command: list[str], environment: Mapping[str, str], label: str, cwd: Path | None = None) -> None:
    """Run a smoke-test command and report captured output only when it fails."""
    try:
        result = subprocess.run(command, check=False, capture_output=True, text=True, env=dict(environment), cwd=cwd)
    except OSError as exc:
        raise DistributionArtifactError(f"{label} could not start: {exc}") from exc
    if result.returncode:
        output = "\n".join(part for part in (result.stdout.strip(), result.stderr.strip()) if part)
        raise DistributionArtifactError(f"{label} failed with exit code {result.returncode}:\n{output}")


def _smoke_test_pair(
    runtime: Path,
    tools: Path,
    runtime_version: str,
    tools_version: str,
    kind: str,
) -> None:
    """Install a wheel pair or sdist pair into a clean venv and exercise the CLI.

    The environment is created without ``--system-site-packages`` so no package
    is inherited from the outer Pixi environment. Dependencies are resolved
    normally (``--no-deps`` is not passed), so the installed distributions pull
    their declared requirements. For sdists, PEP 517 build isolation is left
    enabled so the build backend -- Maturin for the runtime, setuptools for the
    tools -- is provisioned from the declared ``[build-system] requires`` rather
    than from an ambient backend.
    """
    with tempfile.TemporaryDirectory(prefix=f"narthex-{kind}-smoke-") as temporary:
        venv_path = Path(temporary) / "venv"
        environment = _clean_environment()
        _run(
            [sys.executable, "-m", "venv", str(venv_path)],
            environment,
            f"creating the {kind} smoke-test environment",
        )
        if os.name == "nt":
            python = venv_path / "Scripts" / "python.exe"
            cli = venv_path / "Scripts" / "narthex.exe"
        else:
            python = venv_path / "bin" / "python"
            cli = venv_path / "bin" / "narthex"

        _run(
            [
                str(python),
                "-m",
                "pip",
                "install",
                "--quiet",
                "--disable-pip-version-check",
                str(runtime),
                str(tools),
            ],
            environment,
            f"installing the {kind} artifacts",
        )

        environment["EXPECTED_NARTHEX_VERSION"] = runtime_version
        environment["EXPECTED_NARTHEX_TOOLS_VERSION"] = tools_version
        verify_install = """
import importlib.metadata
import os
import sys
from pathlib import Path
import narthex
import narthex_native
import narthex_tools

prefix = Path(sys.prefix).resolve()
for module in (narthex, narthex_native, narthex_tools):
    if not Path(module.__file__).resolve().is_relative_to(prefix):
        raise SystemExit(f"{module.__name__} was not imported from the smoke-test venv: {module.__file__}")
assert importlib.metadata.version("narthex") == os.environ["EXPECTED_NARTHEX_VERSION"]
assert importlib.metadata.version("narthex-tools") == os.environ["EXPECTED_NARTHEX_TOOLS_VERSION"]
assert narthex_native.version()

from narthex import App

probe = App("artifact-probe")


@probe.cmd
def ping() -> str:
    return "native artifact"


code, records = probe.invoke(["ping"])
assert (code, records) == (0, ["native artifact"]), (code, records)
"""
        _run([str(python), "-c", verify_install], environment, f"importing the {kind} artifacts")
        _run([str(cli), "--help"], environment, f"running the {kind} narthex console script")

        # Exercise the example's dataclass list renderer as well as import:
        # a wheel can contain the extension and still route a renderer through
        # the wrong value shape. The example is input to this repository gate,
        # not part of either published distribution.
        invoice_probe = """
import os
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
os.environ["INVOICE_FILE"] = sys.argv[2]

from invoice.app import app
from narthex.testing import run

assert run(app, "new", "Ada", "1200").code == 0
listed = run(app, "list", tty=True)
assert listed.code == 0, listed.err
assert "#1" in listed.out, listed.out
assert "Ada" in listed.out, listed.out
assert "open" in listed.out, listed.out
"""
        with tempfile.TemporaryDirectory(prefix=f"narthex-{kind}-invoice-") as temporary:
            _run(
                [str(python), "-c", invoice_probe, str(ROOT / "examples" / "invoice-py"), str(Path(temporary) / "invoices.json")],
                environment,
                f"running the {kind} invoice renderer",
            )


#: What the suite needs that the runtime wheel does not declare: the test harness.
SUITE_REQUIREMENTS: tuple[str, ...] = (
    "pytest",
    "pytest-asyncio",
    "pytest-bdd",
    "hypothesis",
    "jsonschema",
    "pyyaml",
)


def suite_command(python: Path) -> list[str]:
    """The command that runs the package suite against what a virtual environment holds.

    ``-o pythonpath=`` is the whole point: ``packages/narthex/pyproject.toml`` puts
    ``src`` on ``sys.path`` so the suite runs from a bare checkout, and that
    setting would silently shadow the installed wheel with the source tree.
    """
    return [str(python), "-m", "pytest", "tests", "-q", "-o", "pythonpath=", "-p", "no:cacheprovider"]


def run_installed_suite(artifacts: dict[str, dict[str, Path]], versions: Mapping[str, str]) -> None:
    """Run the package suite from the installed wheels (task-41 AC#4).

    The environment is the one the smoke test builds: a clean virtual environment
    that has never seen the checkout, with the two wheels installed from
    ``dist/`` and their extras on top. ``PYTHONPATH`` is cleared and the pytest
    configuration's own ``pythonpath`` is overridden, so ``narthex`` and
    ``narthex_native`` resolve to the wheel -- a suite that imports the source
    tree would pass whether or not the artifact works.
    """
    with tempfile.TemporaryDirectory(prefix="narthex-installed-suite-") as temporary:
        venv_path = Path(temporary) / "venv"
        environment = _clean_environment()
        _run([sys.executable, "-m", "venv", str(venv_path)], environment, "creating the installed-suite environment")
        python = venv_path / ("Scripts" if os.name == "nt" else "bin") / ("python.exe" if os.name == "nt" else "python")
        _run(
            [
                str(python),
                "-m",
                "pip",
                "install",
                "--quiet",
                "--disable-pip-version-check",
                f"{artifacts['narthex']['wheel']}[all]",
                str(artifacts["narthex-tools"]["wheel"]),
                *SUITE_REQUIREMENTS,
            ],
            environment,
            "installing the wheels and the test harness",
        )
        environment["EXPECTED_NARTHEX_VERSION"] = versions["narthex"]
        _run(
            [str(python), "-c", _INSTALLED_PROBE],
            environment,
            "confirming the suite will import the installed runtime",
        )
        # From the package directory: that is where the pytest configuration lives,
        # and running from the repository root would pick up the root configuration
        # instead -- the one that puts the source trees on `sys.path`.
        _run(
            suite_command(python),
            environment,
            "running the suite against the installed wheels",
            cwd=ROOT / "packages" / "narthex",
        )


#: Assert the interpreter the suite runs on has no route to the checkout.
_INSTALLED_PROBE = """
import os
import sys
from pathlib import Path

import importlib.metadata
import narthex
import narthex_native

prefix = Path(sys.prefix).resolve()
for module in (narthex, narthex_native):
    if not Path(module.__file__).resolve().is_relative_to(prefix):
        raise SystemExit(f"{module.__name__} would be imported from {module.__file__}, not from the installed wheel")
assert importlib.metadata.version("narthex") == os.environ["EXPECTED_NARTHEX_VERSION"]
"""


def smoke_test_artifacts(artifacts: dict[str, dict[str, Path]], versions: Mapping[str, str]) -> None:
    """Exercise both wheel distributions and both source distributions."""
    for kind in ("wheel", "sdist"):
        _smoke_test_pair(
            artifacts["narthex"][kind],
            artifacts["narthex-tools"][kind],
            versions["narthex"],
            versions["narthex-tools"],
            kind,
        )


def main() -> None:
    """Fail unless all four artifacts are consistent, installable, and runnable."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dist_dir", nargs="?", type=Path, default=ROOT / "dist")
    parser.add_argument(
        "--suite",
        action="store_true",
        help="also run the package suite against the installed wheels (task-41 AC#4)",
    )
    args = parser.parse_args()

    try:
        _check_release_platform(ROOT)
        versions = release_metadata.read_release_versions(ROOT)
        artifacts = inspect_artifacts(args.dist_dir, ROOT)
        smoke_test_artifacts(artifacts, versions)
        if args.suite:
            run_installed_suite(artifacts, versions)
    except (DistributionArtifactError, release_metadata.ReleaseMetadataError) as exc:
        raise SystemExit(str(exc)) from exc

    print("Validated and smoke-tested both wheels and both source distributions:")
    if args.suite:
        print("  and ran the package suite against the installed wheels")
    for distribution in release_metadata.DISTRIBUTIONS:
        for kind in ("wheel", "sdist"):
            print(f"  {distribution} {versions[distribution]} {kind}: {artifacts[distribution][kind].name}")


if __name__ == "__main__":
    main()
