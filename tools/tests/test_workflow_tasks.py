"""Repository workflow operations stay testable outside GitHub Actions."""

from __future__ import annotations

import json
import subprocess
import sys
import tomllib
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml  # type: ignore[import-untyped]

from narthex_repo import workflow_tasks


def completed(command: list[str], *, returncode: int = 0, stdout: str = "", stderr: str = "") -> subprocess.CompletedProcess[str]:
    """Build one result in the shape returned by the workflow helper's subprocess calls."""
    return subprocess.CompletedProcess(command, returncode, stdout, stderr)


def git(repository: Path, *arguments: str) -> str:
    """Run Git in a fixture repository and return stdout."""
    result = subprocess.run(["git", *arguments], cwd=repository, check=True, capture_output=True, text=True)
    return result.stdout.strip()


def test_release_check_ancestry_accepts_default_branch_commit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A release commit passes only after the default branch ref is fetched."""
    remote = tmp_path / "remote.git"
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    subprocess.run(["git", "init", "--bare", "--initial-branch=main", str(remote)], cwd=tmp_path, check=True, capture_output=True)
    git(checkout, "init", "--initial-branch=main")
    git(checkout, "config", "user.name", "workflow test")
    git(checkout, "config", "user.email", "workflow-test@example.invalid")
    (checkout / "README.md").write_text("release fixture\n", encoding="utf-8")
    git(checkout, "add", "README.md")
    git(checkout, "commit", "-m", "test: create release fixture")
    release_sha = git(checkout, "rev-parse", "HEAD")
    git(checkout, "remote", "add", "origin", str(remote))
    git(checkout, "push", "origin", "main")
    monkeypatch.setattr(workflow_tasks, "ROOT", checkout)
    monkeypatch.setenv("RELEASE_SHA", release_sha)
    monkeypatch.setenv("DEFAULT_BRANCH", "main")

    def run(command: list[str], *, cwd: Path = checkout) -> subprocess.CompletedProcess[str]:
        result = subprocess.run(command, cwd=cwd, check=False, capture_output=True, text=True)
        if result.returncode:
            raise SystemExit(result.returncode)
        return result

    def run_quietly(command: list[str], *, cwd: Path = checkout) -> subprocess.CompletedProcess[str]:
        return subprocess.run(command, cwd=cwd, check=False, capture_output=True, text=True)

    monkeypatch.setattr(workflow_tasks, "_run", run)
    monkeypatch.setattr(workflow_tasks, "_run_quietly", run_quietly)

    workflow_tasks.release_check_ancestry()

    assert git(checkout, "rev-parse", "refs/remotes/origin/main") == release_sha


def test_release_clean_and_stage_use_only_distribution_directories(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The release tasks delete stale output, then stage all built distributions."""
    monkeypatch.setattr(workflow_tasks, "ROOT", tmp_path)
    runtime_dist = tmp_path / "packages/narthex/dist"
    tools_dist = tmp_path / "packages/narthex-tools/dist"
    runtime_dist.mkdir(parents=True)
    tools_dist.mkdir(parents=True)
    (runtime_dist / "narthex.whl").write_bytes(b"stale runtime")
    (tools_dist / "narthex_tools.whl").write_bytes(b"stale tools")
    (tmp_path / "dist").mkdir()
    (tmp_path / "dist/stale.txt").write_text("stale", encoding="utf-8")

    workflow_tasks.release_clean_artifacts()

    assert not runtime_dist.exists()
    assert not tools_dist.exists()
    assert not (tmp_path / "dist").exists()

    runtime_dist.mkdir(parents=True)
    tools_dist.mkdir(parents=True)
    (runtime_dist / "narthex.whl").write_bytes(b"runtime")
    (runtime_dist / "narthex.tar.gz").write_bytes(b"runtime sdist")
    (tools_dist / "narthex_tools.whl").write_bytes(b"tools")
    (tools_dist / "narthex_tools.tar.gz").write_bytes(b"tools sdist")
    workflow_tasks.release_stage_artifacts()

    staged = sorted(path.name for path in (tmp_path / "dist").iterdir())
    assert staged == ["narthex.tar.gz", "narthex.whl", "narthex_tools.tar.gz", "narthex_tools.whl"]
    assert (tmp_path / "dist/narthex.whl").read_bytes() == b"runtime"


def test_github_release_task_edits_an_existing_release(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Existing releases are refreshed using the downloaded release notes."""
    notes = tmp_path / "release-notes/RELEASE_NOTES.md"
    notes.parent.mkdir()
    notes.write_text("release notes\n", encoding="utf-8")
    monkeypatch.setattr(workflow_tasks, "ROOT", tmp_path)
    monkeypatch.setenv("RELEASE_TAG", "v1.2.3")
    commands: list[list[str]] = []

    def fake_run(command: list[str], *, cwd: Path = tmp_path, title: str = "workflow-task") -> subprocess.CompletedProcess[str]:
        commands.append(command)
        return completed(command)

    monkeypatch.setattr(workflow_tasks, "_run", fake_run)
    monkeypatch.setattr(workflow_tasks, "_run_quietly", fake_run)

    workflow_tasks.release_create_github_release()

    assert commands == [
        ["gh", "release", "view", "v1.2.3"],
        ["gh", "release", "edit", "v1.2.3", "--title", "v1.2.3", "--notes-file", str(notes)],
    ]


def test_isolock_preflight_checks_destination_before_writing_git_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The preflight accepts only this repository's storage URL and fixed ref."""
    (tmp_path / "isolock.toml").write_text(
        '[storage]\nsource = "https://github.com/Archont561/narthex.git"\nreference = "isolock/v1"\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(workflow_tasks, "ROOT", tmp_path)
    monkeypatch.setenv("DEFAULT_BRANCH", "main")
    monkeypatch.setenv("GITHUB_REF_NAME", "main")
    monkeypatch.setenv("GITHUB_REPOSITORY", "Archont561/narthex")
    monkeypatch.setenv("STORAGE_CONFIG", "isolock.toml")
    commands: list[list[str]] = []

    def fake_run(command: list[str], *, cwd: Path = tmp_path, title: str = "workflow-task") -> subprocess.CompletedProcess[str]:
        commands.append(command)
        return completed(command)

    monkeypatch.setattr(workflow_tasks, "_run", fake_run)

    workflow_tasks.isolock_preflight()

    assert commands == [
        ["git", "remote", "set-url", "origin", "https://github.com/Archont561/narthex.git"],
        ["git", "config", "user.name", "github-actions[bot]"],
        ["git", "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com"],
        ["isolock", "config", "check", "--config", "isolock.toml"],
    ]


def test_isolock_payload_dispatch_uses_literal_pins_and_downloads_reviewed_sources(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Package selections stay separate argv entries and use only the chosen manifest."""
    (tmp_path / "isolock.ingest.json").write_text('{"schema-version": 1, "artifacts": []}\n', encoding="utf-8")
    monkeypatch.setattr(workflow_tasks, "ROOT", tmp_path)
    monkeypatch.setenv("ISOLOCK_CONFIG", "isolock.toml")
    monkeypatch.setenv("ISOLOCK_MANIFEST", "isolock.ingest.json")
    monkeypatch.setenv("ISOLOCK_REGISTRY", "generic")
    monkeypatch.setenv("ISOLOCK_GENERIC_SOURCE", "download")
    monkeypatch.setenv("ISOLOCK_PACKAGES", "isolock==9.9.9 pixi==9.9.9")
    commands: list[list[str]] = []

    def fake_run(command: list[str], *, cwd: Path = tmp_path, title: str = "workflow-task") -> subprocess.CompletedProcess[str]:
        commands.append(command)
        return completed(command)

    monkeypatch.setattr(workflow_tasks, "_run", fake_run)

    workflow_tasks.isolock_publish_payloads()

    assert commands == [
        ["git", "ls-files", "--error-unmatch", "--", "isolock.ingest.json"],
        [
            "isolock",
            "ingest",
            "--config",
            "isolock.toml",
            "--manifest",
            "isolock.ingest.json",
            "--registry",
            "generic",
            "--download",
            "--",
            "isolock==9.9.9",
            "pixi==9.9.9",
        ],
        [
            "isolock",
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
            "isolock==9.9.9",
            "pixi==9.9.9",
        ],
    ]


def test_isolock_profile_requires_a_tracked_plan(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Profile publication refuses a generated but untracked plan."""
    plan = tmp_path / ".isolock/plans/dev-linux-64.lock"
    plan.parent.mkdir(parents=True)
    plan.write_text("manifest sha256 1234\n", encoding="utf-8")
    monkeypatch.setattr(workflow_tasks, "ROOT", tmp_path)
    monkeypatch.setenv("ISOLOCK_CONFIG", "isolock.toml")
    monkeypatch.setenv("ISOLOCK_PROFILE", "dev")
    monkeypatch.setenv("ISOLOCK_PLATFORM", "linux-64")
    calls: list[list[str]] = []

    def fake_quietly(command: list[str], *, cwd: Path = tmp_path) -> subprocess.CompletedProcess[str]:
        calls.append(command)
        return completed(command, returncode=1)

    def forbidden_run(command: list[str], *, cwd: Path = tmp_path) -> subprocess.CompletedProcess[str]:
        raise AssertionError(f"unexpected command: {command}")

    monkeypatch.setattr(workflow_tasks, "_run_quietly", fake_quietly)
    monkeypatch.setattr(workflow_tasks, "_run", forbidden_run)

    with pytest.raises(SystemExit, match="No tracked reviewed Isolock plan"):
        workflow_tasks.isolock_publish_profile()

    assert calls == [["git", "ls-files", "--error-unmatch", "--", ".isolock/plans/dev-linux-64.lock"]]


def _workspace(root: Path, version: str) -> None:
    """Write the one manifest line the crates publish reads its version from."""
    root.mkdir(parents=True, exist_ok=True)
    (root / "Cargo.toml").write_text(
        f'[workspace]\nmembers = ["crates/*"]\n\n[workspace.package]\nversion = "{version}"\n',
        encoding="utf-8",
    )


def test_crates_publish_refuses_a_tag_the_crates_do_not_carry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A release named v0.1.0 must not ship 0.2.0 crates, and says so before publishing."""
    _workspace(tmp_path, "0.2.0")
    monkeypatch.setattr(workflow_tasks, "ROOT", tmp_path)
    monkeypatch.setenv("RELEASE_TAG", "v0.1.0")
    published: list[str] = []

    def fake_publish(crate: str) -> subprocess.CompletedProcess[str]:
        published.append(crate)
        return completed(["cargo"])

    monkeypatch.setattr(workflow_tasks, "_publish", fake_publish)

    with pytest.raises(SystemExit, match="does not name the workspace version"):
        workflow_tasks.crates_publish()

    assert published == []


def test_crates_publish_skips_versions_already_on_the_registry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A re-run of a finished release publishes nothing."""
    _workspace(tmp_path, "0.2.0")
    monkeypatch.setattr(workflow_tasks, "ROOT", tmp_path)
    monkeypatch.setenv("RELEASE_TAG", "v0.2.0")
    monkeypatch.setattr(workflow_tasks, "_is_published", lambda crate, version: True)
    published: list[str] = []

    def fake_publish(crate: str) -> subprocess.CompletedProcess[str]:
        published.append(crate)
        return completed(["cargo"])

    monkeypatch.setattr(workflow_tasks, "_publish", fake_publish)

    workflow_tasks.crates_publish()

    assert published == []


def test_crates_publish_retries_only_while_the_index_catches_up(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A dependency the registry has not indexed yet is retried; the order is the dependency order."""
    _workspace(tmp_path, "0.2.0")
    monkeypatch.setattr(workflow_tasks, "ROOT", tmp_path)
    monkeypatch.setenv("RELEASE_TAG", "v0.2.0")
    monkeypatch.setattr(workflow_tasks, "_is_published", lambda crate, version: False)
    lagging = completed(["cargo"], returncode=101, stderr="error: failed to select a version for the requirement `narthex-core`")
    answers = {
        "narthex-core": [completed(["cargo"])],
        "narthex-macros": [lagging, completed(["cargo"])],
        "narthex": [completed(["cargo"])],
        "narthex-tools": [completed(["cargo"])],
    }
    attempts: list[str] = []
    pauses: list[int] = []

    def fake_publish(crate: str) -> subprocess.CompletedProcess[str]:
        attempts.append(crate)
        return answers[crate].pop(0) if len(answers[crate]) > 1 else answers[crate][0]

    monkeypatch.setattr(workflow_tasks, "_publish", fake_publish)
    monkeypatch.setattr(workflow_tasks, "time", SimpleNamespace(sleep=pauses.append))

    workflow_tasks.crates_publish()

    assert attempts == ["narthex-core", "narthex-macros", "narthex-macros", "narthex", "narthex-tools"]
    assert pauses == [workflow_tasks.PUBLISH_PAUSE_SECONDS]


def test_crates_publish_stops_on_a_failure_the_index_does_not_explain(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A refused token is not a replication delay: it fails at once, with cargo's own words."""
    _workspace(tmp_path, "0.2.0")
    monkeypatch.setattr(workflow_tasks, "ROOT", tmp_path)
    monkeypatch.setenv("RELEASE_TAG", "v0.2.0")
    monkeypatch.setattr(workflow_tasks, "_is_published", lambda crate, version: False)
    refused = completed(["cargo"], returncode=101, stderr="error: 401 Unauthorized: token is not valid")
    attempts: list[str] = []

    def fake_publish(crate: str) -> subprocess.CompletedProcess[str]:
        attempts.append(crate)
        return refused

    def refuse_to_wait(seconds: int) -> None:
        pytest.fail(f"a refused token is not retried, but the task waited {seconds}s")

    monkeypatch.setattr(workflow_tasks, "_publish", fake_publish)
    monkeypatch.setattr(workflow_tasks, "time", SimpleNamespace(sleep=refuse_to_wait))

    with pytest.raises(SystemExit, match="did not publish"):
        workflow_tasks.crates_publish()

    assert attempts == ["narthex-core"]


def test_a_failing_command_keeps_its_tail_as_annotations(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """The step log is not fetchable everywhere; the annotations are, so a failure says why."""
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    script = "import sys; print('fetching a.conda'); print('error: digest mismatch'); sys.exit(3)"

    with pytest.raises(SystemExit, match="3"):
        workflow_tasks._run([sys.executable, "-c", script], cwd=tmp_path, title="isolock-publish-payloads")

    out = capsys.readouterr().out
    assert "fetching a.conda" in out
    assert "::error title=isolock-publish-payloads::error: digest mismatch" in out


def test_a_refused_operation_annotates_its_reason(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """A validation message is the failure's whole story, so it belongs in the annotation too."""
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setattr(sys, "argv", ["workflow_tasks", "isolock-publish-payloads"])

    def refuse() -> None:
        raise SystemExit("Provide at least one exact NAME==VERSION selection.")

    monkeypatch.setattr(workflow_tasks, "isolock_publish_payloads", refuse)

    with pytest.raises(SystemExit):
        workflow_tasks.main()

    assert "::error title=isolock-publish-payloads::Provide at least one exact NAME==VERSION selection." in capsys.readouterr().out


def test_pixi_lock_commit_pushes_the_lock_the_solve_wrote(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A pin can only move forward through the workflow that commits the new lock."""
    (tmp_path / "pixi.lock").write_text("version: 7\n", encoding="utf-8")
    monkeypatch.setattr(workflow_tasks, "ROOT", tmp_path)
    # CI exports GITHUB_HEAD_REF for a pull-request head; the fixture names its own.
    monkeypatch.delenv("GITHUB_HEAD_REF", raising=False)
    monkeypatch.delenv("GITHUB_HEAD_REF", raising=False)
    monkeypatch.setenv("GITHUB_REF_NAME", "branch")
    commands: list[list[str]] = []

    def fake_run(command: list[str], *, cwd: Path = tmp_path, title: str = "workflow-task") -> subprocess.CompletedProcess[str]:
        commands.append(command)
        return completed(command)

    def fake_quietly(command: list[str], *, cwd: Path = tmp_path) -> subprocess.CompletedProcess[str]:
        commands.append(command)
        return completed(command, stdout=" M pixi.lock\n")

    monkeypatch.setattr(workflow_tasks, "_run", fake_run)
    monkeypatch.setattr(workflow_tasks, "_run_quietly", fake_quietly)

    workflow_tasks.pixi_lock_commit()

    assert commands[0] == ["git", "status", "--porcelain", "--", "pixi.lock"]
    assert commands[1] == ["git", "config", "user.name", "github-actions[bot]"]
    assert ["git", "add", "-A", "--", "pixi.lock"] in commands
    assert ["git", "commit", "-m", "build(pixi): resolve and commit pixi.lock"] in commands
    assert commands[-1] == ["git", "push", "origin", "HEAD:branch"]


def test_pixi_lock_commit_leaves_a_matching_lock_alone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A solve that changed nothing must not produce an empty commit."""
    (tmp_path / "pixi.lock").write_text("version: 7\n", encoding="utf-8")
    monkeypatch.setattr(workflow_tasks, "ROOT", tmp_path)
    # CI exports GITHUB_HEAD_REF for a pull-request head; the fixture names its own.
    monkeypatch.delenv("GITHUB_HEAD_REF", raising=False)
    monkeypatch.setenv("GITHUB_REF_NAME", "branch")
    commands: list[list[str]] = []

    def record_run(command: list[str], *, cwd: Path = tmp_path, title: str = "workflow-task") -> subprocess.CompletedProcess[str]:
        commands.append(command)
        return completed(command)

    def clean_status(command: list[str], *, cwd: Path = tmp_path) -> subprocess.CompletedProcess[str]:
        return completed(command, stdout="")

    monkeypatch.setattr(workflow_tasks, "_run", record_run)
    monkeypatch.setattr(workflow_tasks, "_run_quietly", clean_status)

    workflow_tasks.pixi_lock_commit()

    assert commands == []


def test_isolock_refresh_plan_unions_the_profiles_and_drops_superseded_objects(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every profile gets a plan; the manifests hold their union, not the last one derived."""
    monkeypatch.setattr(workflow_tasks, "ROOT", tmp_path)
    monkeypatch.delenv("GITHUB_HEAD_REF", raising=False)
    monkeypatch.setenv("GITHUB_REF_NAME", "branch")
    monkeypatch.setenv("ISOLOCK_CONFIG", "isolock.toml")
    monkeypatch.setenv("ISOLOCK_PROFILES", "dev lint")
    monkeypatch.setenv("ISOLOCK_PLATFORM", "linux-64")
    plans = tmp_path / ".isolock" / "plans"
    objects = plans / "objects"
    objects.mkdir(parents=True)
    (objects / "superseded.json").write_text("{}\n", encoding="utf-8")
    file_uri = "file://pixi.lock"
    commands: list[list[str]] = []
    payloads = {
        "dev": {"schema-version": 1, "artifacts": [{"registry": "conda", "name": "ruff", "version": "0.17.8", "filename": "ruff.conda"}]},
        "lint": {"schema-version": 1, "artifacts": [{"registry": "conda", "name": "vale", "version": "3.32.0", "filename": "vale.conda"}]},
    }

    def profile_of(command: list[str]) -> str:
        return command[command.index("--profile") + 1]

    def fake_run(command: list[str], *, cwd: Path = tmp_path, title: str = "workflow-task") -> subprocess.CompletedProcess[str]:
        commands.append(command)
        if command[:2] == ["isolock", "plan"]:
            plan = plans / f"{profile_of(command)}-linux-64.lock"
            plan.write_text(json.dumps({"profile": profile_of(command)}, indent=2) + "\n", encoding="utf-8")
            (objects / f"{workflow_tasks._plan_digest(plan)}.json").write_text(plan.read_text(encoding="utf-8"), encoding="utf-8")
        return completed(command)

    def fake_quietly(command: list[str], *, cwd: Path = tmp_path) -> subprocess.CompletedProcess[str]:
        commands.append(command)
        if command[:2] == ["isolock", "ingest-pins"]:
            if "--inputs" in command:
                artifact = {"registry": "generic", "name": "pixi-lock", "version": "abc", "source": file_uri}
                return completed(command, stdout=json.dumps({"schema-version": 1, "artifacts": [artifact]}))
            return completed(command, stdout=json.dumps(payloads[profile_of(command)]))
        return completed(command, stdout=" M isolock.ingest.json\n")

    monkeypatch.setattr(workflow_tasks, "_run", fake_run)
    monkeypatch.setattr(workflow_tasks, "_run_quietly", fake_quietly)

    workflow_tasks.isolock_refresh_plan()

    published = json.loads((tmp_path / "isolock.ingest.json").read_text(encoding="utf-8"))["artifacts"]
    assert [record["name"] for record in published] == ["ruff", "vale"]
    assert file_uri in (tmp_path / "isolock.inputs.json").read_text(encoding="utf-8")
    assert sorted(p.name for p in objects.iterdir()) == sorted(
        f"{workflow_tasks._plan_digest(plans / f'{profile}-linux-64.lock')}.json" for profile in ("dev", "lint")
    )
    assert ["git", "add", "-A", "--", ".isolock/plans", "isolock.ingest.json", "isolock.inputs.json"] in commands
    assert ["git", "commit", "-m", "build(isolock): re-plan and re-derive the pinned manifest"] in commands
    assert commands[-1] == ["git", "push", "origin", "HEAD:branch"]


def test_isolock_dispatch_default_names_the_seed_the_tree_pins() -> None:
    """The dispatch default is the seed the config materializes, not a remembered version."""
    repo = Path(workflow_tasks.__file__).resolve().parents[3]
    config = tomllib.loads((repo / "isolock.toml").read_text(encoding="utf-8"))
    seed = config["profiles"]["dev"]["platform-tools"]["linux-64"]["seeds"]["isolock"]
    workflow = yaml.safe_load((repo / ".github/workflows/isolock.yml").read_text(encoding="utf-8"))
    # PyYAML reads the `on` key as boolean true; accept either spelling.
    inputs = (workflow.get("on") or workflow[True])["workflow_dispatch"]["inputs"]
    assert f"isolock=={seed['version']}" in inputs["packages"]["default"].split()
