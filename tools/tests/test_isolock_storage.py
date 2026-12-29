"""A temporary bare Git remote exercises Isolock publication and bootstrap restore."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Isolock bootstrap is exercised on linux-64")


def _run(command: list[str], *, cwd: Path) -> subprocess.CompletedProcess[str]:
    """Run one fixture command and retain diagnostics if the integration fails."""
    return subprocess.run(command, cwd=cwd, check=True, capture_output=True, text=True)


def _git(git: str, repository: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    """Run Git against a fixture repository without relying on the caller's checkout."""
    return _run([git, *arguments], cwd=repository)


def test_publish_to_local_orphan_ref_and_restore_profile(tmp_path: Path) -> None:
    """The storage ref starts orphaned and a fresh checkout restores its seed offline."""
    isolock = shutil.which("isolock")
    git = shutil.which("git")
    if isolock is None or git is None:
        pytest.skip("the isolated transport test requires the Pixi Isolock and Git executables")

    reported = _run([isolock, "--version"], cwd=tmp_path).stdout.split()
    assert reported[:1] == ["isolock"], f"unexpected version banner: {reported}"
    # The seed the fixture publishes is the CLI under test, whatever Pixi pins,
    # so the fixture names it with the version that CLI reports.
    version = reported[1]
    storage = tmp_path / "storage.git"
    source = tmp_path / "source"
    restore = tmp_path / "restore"
    source.mkdir()
    restore.mkdir()
    _run([git, "init", "--bare", "--initial-branch=main", str(storage)], cwd=tmp_path)

    seed = source / "isolock-linux-x86_64"
    shutil.copy2(isolock, seed)
    with seed.open("rb") as seed_file:
        digest = hashlib.file_digest(seed_file, "sha256").hexdigest()

    config = f"""schema-version = 1

[storage]
cas-dir = ".isolock/cas"
transport = "git"
source = {json.dumps(str(storage))}
reference = "isolock/v1"

[profiles.default]
provider = "standalone"
platforms = ["linux-64"]

[profiles.default.platform-tools.linux-64.seeds.isolock]
version = "{version}"
platform = "linux-64"
digest = "{digest}"
filename = "isolock-linux-x86_64"
source = "https://example.invalid/isolock"
format = "raw"
"""
    (source / "isolock.toml").write_text(config, encoding="utf-8")
    ingest_manifest = {
        "schema-version": 1,
        "artifacts": [
            {
                "registry": "generic",
                "name": "isolock",
                "version": version,
                "sha256": digest,
                "filename": seed.name,
                "source": "https://example.invalid/isolock",
            }
        ],
    }
    (source / "isolock.ingest.json").write_text(json.dumps(ingest_manifest, indent=2) + "\n", encoding="utf-8")
    (source / "README.md").write_text("Local Isolock transport fixture.\n", encoding="utf-8")

    _git(git, source, "init", "--initial-branch=main")
    _git(git, source, "config", "user.name", "Isolock integration test")
    _git(git, source, "config", "user.email", "isolock-test@example.invalid")
    _git(git, source, "add", "README.md", "isolock.toml", "isolock.ingest.json", seed.name)
    _git(git, source, "commit", "-m", "test: create isolated storage fixture")
    _git(git, source, "remote", "add", "origin", str(storage))

    _run([isolock, "config", "check", "--config", "isolock.toml"], cwd=source)
    _run([isolock, "ingest", "--manifest", "isolock.ingest.json", "--artifacts", "."], cwd=source)
    _run(
        [
            isolock,
            "push",
            "--config",
            "isolock.toml",
            "--manifest",
            "isolock.ingest.json",
            "--registry",
            "generic",
            "--remote",
            "origin",
            "--",
            f"isolock=={version}",
        ],
        cwd=source,
    )

    root_commit = _git(git, tmp_path, "--git-dir", str(storage), "rev-list", "--max-parents=0", "refs/heads/isolock/v1").stdout.strip()
    root_line = _git(git, tmp_path, "--git-dir", str(storage), "rev-list", "--parents", "-n", "1", root_commit).stdout.split()
    assert root_line == [root_commit], "the first storage commit must have no parent"

    _run([isolock, "plan", "--config", "isolock.toml", "--profile", "default", "--platform", "linux-64"], cwd=source)
    _run([isolock, "seed-manifest", "--config", "isolock.toml", "--profile", "default", "--platform", "linux-64"], cwd=source)
    _run([isolock, "push", "--config", "isolock.toml", "--profile", "default", "--platform", "linux-64", "--remote", "origin"], cwd=source)

    (restore / ".isolock" / "seeds").mkdir(parents=True)
    shutil.copy2(source / "isolock.toml", restore / "isolock.toml")
    shutil.copy2(source / "isolock.ingest.json", restore / "isolock.ingest.json")
    shutil.copy2(source / ".isolock" / "bootstrap.sh", restore / ".isolock" / "bootstrap.sh")
    shutil.copy2(
        source / ".isolock" / "seeds" / "default-linux-64.manifest",
        restore / ".isolock" / "seeds" / "default-linux-64.manifest",
    )
    (restore / "README.md").write_text("Fresh Isolock restore fixture.\n", encoding="utf-8")
    _git(git, restore, "init", "--initial-branch=main")
    _git(git, restore, "config", "user.name", "Isolock restore test")
    _git(git, restore, "config", "user.email", "isolock-restore@example.invalid")
    _git(git, restore, "add", "README.md", "isolock.toml", "isolock.ingest.json", ".isolock/bootstrap.sh", ".isolock/seeds")
    _git(git, restore, "commit", "-m", "test: create fresh restore fixture")
    _git(git, restore, "remote", "add", "origin", str(storage))

    _run(["sh", ".isolock/bootstrap.sh", "--profile", "default", "--platform", "linux-64", "--remote"], cwd=restore)

    restored_seed = restore / ".isolock" / "bin" / ".seeds" / digest / "isolock"
    profile_launcher = restore / ".isolock" / "profiles" / "default" / "linux-64" / "bin" / "isolock"
    assert restored_seed.is_file()
    assert profile_launcher.is_file()
    with restored_seed.open("rb") as restored_file:
        assert hashlib.file_digest(restored_file, "sha256").hexdigest() == digest
    assert _run([str(profile_launcher), "--version"], cwd=restore).stdout.strip() == f"isolock {version}"

    published_root = _git(git, tmp_path, "--git-dir", str(storage), "rev-list", "--max-parents=0", "refs/heads/isolock/v1").stdout.strip()
    assert published_root == root_commit
