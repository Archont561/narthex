"""Prove the crates the publisher would send are the crates a registry accepts.

The four library crates reach crates.io only from a `v*` tag (`release.yml`'s
`crates` job), so the first tagged release is otherwise the first time their
archives are built. Everything a registry refuses is knowable long before that:
a README the packaging step leaves outside the crate, a dependency that keeps
its `path`, a manifest without the description or the licence crates.io insists
on, a version the tag does not name. This check builds each archive the way the
publisher will and reads it back, so the gate and the release rehearsal see
those answers before a tag does.

An archive is also *resolved* before it is written: `cargo package` prepares the
packaged manifest for upload against the registry the crate will live in, and
between releases that registry holds no 0.2.0 of these crates at all. Each crate
is therefore packaged with `crates-io` patched at this tree (`_patch_arguments`)
-- the same sources, at the versions the tag would send -- and with
`--no-verify`, which leaves the archive's own build to `cargo publish`: that is
the step the registry asks for, it happens in dependency order, and the
index-lag retry waits for it there (`workflow_tasks.PUBLISHED_CRATES`, doc-30
section 2.1). `--offline` cannot stand in for the patch: it drops the index the
archive's own requirements are read against.
"""

from __future__ import annotations

import subprocess
import sys
import tarfile
import tomllib
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

ROOT = Path(__file__).resolve().parents[3]

#: What the registry receives, in the order the release publishes it: a crate's
#: dependencies have to be there before it is, so this is the dependency order
#: and not an alphabetical one.
PUBLISHED_CRATES = ("narthex-core", "narthex-macros", "narthex", "narthex-tools")

#: The crate that ships inside the wheel. A crate the registry would accept is a
#: second, silently diverging distribution, so it must refuse to go up at all.
UNPUBLISHED_CRATES = ("narthex-py",)

#: Tables whose entries must not keep a `path` once the manifest is packaged: a
#: `.crate` is resolved against the registry, where a sibling directory is not.
DEPENDENCY_TABLES = ("dependencies", "dev-dependencies", "build-dependencies")


def _dependencies(root: Path, crate: str) -> tuple[str, ...]:
    """The publishable crates one crate's manifest names, optional entries included."""
    document: dict[str, object] = tomllib.loads((root / "crates" / crate / "Cargo.toml").read_text(encoding="utf-8"))
    named = {name for table in DEPENDENCY_TABLES for name in _table(document, table)}
    return tuple(name for name in PUBLISHED_CRATES if name in named)


def published_dependencies(root: Path, crate: str) -> tuple[str, ...]:
    """Everything the crate being packaged reaches inside this workspace, transitively.

    The facade names the macros crate only behind a feature, and the tools crate
    reaches the engine through the facade, so a direct reading of one manifest is
    not enough: the map is walked to its end.
    """
    reached: list[str] = []
    pending = list(_dependencies(root, crate))
    while pending:
        dependency = pending.pop(0)
        if dependency == crate or dependency in reached:
            continue
        reached.append(dependency)
        pending.extend(_dependencies(root, dependency))
    return tuple(name for name in PUBLISHED_CRATES if name in reached)


def _patch_arguments(root: Path, crate: str) -> list[str]:
    """Point `crates-io` at this tree for the crates being released.

    `cargo package` resolves the packaged manifest against the registry before
    it writes an archive, and `--no-verify` does not skip that: between
    releases there is no 0.2.0 of these crates to resolve, so every dependent
    crate stops at "failed to prepare local package for uploading". The patch is
    the honest substitute, not a trick -- the source it points at is the source
    the archive carries, and `--offline` cannot stand in for it: it drops the
    index the archive's own requirements are read against.
    """
    arguments: list[str] = []
    for dependency in published_dependencies(root, crate):
        arguments.extend(["--config", f'patch.crates-io.{dependency}.path="crates/{dependency}"'])
    return arguments


def _cargo_package(root: Path, crate: str) -> int:
    """Build one crate's archive the way the publisher will, and report cargo's answer."""
    command = ["cargo", "package", "-p", crate, "--no-verify", "--locked", *_patch_arguments(root, crate)]
    done = subprocess.run(command, cwd=root, check=False)
    return done.returncode


def _workspace_version(root: Path) -> str:
    """The version every crate carries, read where the workspace pins it."""
    document: dict[str, object] = tomllib.loads((root / "Cargo.toml").read_text(encoding="utf-8"))
    workspace = document.get("workspace")
    package = workspace.get("package") if isinstance(workspace, dict) else None
    version = package.get("version") if isinstance(package, dict) else None
    if not isinstance(version, str):
        raise SystemExit("Cargo.toml has no [workspace.package] version: the crates cannot say what they are")
    return version


def _table(document: dict[str, object], name: str) -> dict[str, object]:
    """One table of a parsed manifest, or an empty one where it is absent."""
    value = document.get(name)
    return value if isinstance(value, dict) else {}


def _manifest_problems(crate: str, version: str, manifest: dict[str, object]) -> list[str]:
    """What the registry and the reader would miss in one packaged manifest."""
    problems: list[str] = []
    package = _table(manifest, "package")
    if package.get("version") != version:
        problems.append(f"{crate}: the archive says version {package.get('version')!r}, the workspace {version!r}")
    for field in ("description", "license"):
        value = package.get(field)
        if not isinstance(value, str) or not value.strip():
            problems.append(f"{crate}: the archive carries no {field}, which crates.io requires")
    for table in DEPENDENCY_TABLES:
        for name, spec in _table(manifest, table).items():
            if isinstance(spec, dict) and "path" in spec:
                problems.append(f"{crate}: the archive keeps `{name}` as a path dependency, which no registry can resolve")
    return problems


def _archive_problems(root: Path, crate: str, version: str) -> list[str]:
    """What one built archive is missing, read out of the archive itself."""
    archive = root / "target" / "package" / f"{crate}-{version}.crate"
    relative = archive.relative_to(root).as_posix()
    if not archive.is_file():
        return [f"{crate}: cargo package answered 0 but wrote no archive at {relative}"]
    inner = f"{crate}-{version}"
    problems: list[str] = []
    try:
        with tarfile.open(archive) as packaged:
            names = packaged.getnames()
            if not any(name.endswith(".rs") for name in names):
                problems.append(f"{crate}: the archive carries no Rust source")
            if f"{inner}/README.md" not in names:
                problems.append(f"{crate}: the archive carries no README.md, so its registry page would be a title and nothing else")
            manifest_member = f"{inner}/Cargo.toml"
            if manifest_member not in names:
                return [*problems, f"{crate}: the archive has no manifest at {manifest_member}"]
            stream = packaged.extractfile(manifest_member)
            if stream is None:
                return [*problems, f"{crate}: the archive's {manifest_member} cannot be read"]
            text = stream.read().decode("utf-8")
    except (tarfile.TarError, UnicodeDecodeError) as error:
        return [*problems, f"{crate}: {relative} cannot be read as a crate archive: {error}"]
    try:
        manifest: dict[str, object] = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        return [*problems, f"{crate}: the archive's manifest is not TOML: {error}"]
    return [*problems, *_manifest_problems(crate, version, manifest)]


def _unpublished_problems(root: Path) -> list[str]:
    """What is wrong with the crates that must never reach the registry."""
    problems: list[str] = []
    for crate in UNPUBLISHED_CRATES:
        document: dict[str, object] = tomllib.loads((root / "crates" / crate / "Cargo.toml").read_text(encoding="utf-8"))
        publish = _table(document, "package").get("publish")
        if publish is not False:
            problems.append(f"{crate}: publish is {publish!r}; the wheel-only crate must refuse the registry")
    return problems


def problems(root: Path = ROOT, runner: Callable[[Path, str], int] | None = None) -> list[str]:
    """Every reason the archives would be refused or arrive incomplete, in publish order."""
    package = runner if runner is not None else _cargo_package
    version = _workspace_version(root)
    found: list[str] = []
    for crate in PUBLISHED_CRATES:
        if package(root, crate) != 0:
            found.append(f"{crate}: cargo package failed")
            continue
        found.extend(_archive_problems(root, crate, version))
    return [*found, *_unpublished_problems(root)]


def main() -> None:
    """Check the four archives and the wheel-only crate, naming each problem it finds."""
    found = problems()
    if found:
        for problem in found:
            print(problem, file=sys.stderr)
        raise SystemExit(f"{len(found)} packaging problem(s): these crates would be refused, or would publish without what a registry page needs")
    unpublished = " and ".join(UNPUBLISHED_CRATES)
    print(f"the {len(PUBLISHED_CRATES)} publishable crates package, and {unpublished} refuses the registry")


if __name__ == "__main__":
    main()
