"""Implement repository workflow steps behind stable Crossgrain task names."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import tomllib
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

#: The crates this repository publishes, in dependency order. The facade depends
#: on core and macros, and the developer-tools crate depends on the facade;
#: `cargo publish` verifies a package against the registry, so a crate whose
#: dependency the index has not seen yet cannot be verified. The order is the
#: algorithm, not a preference.
PUBLISHED_CRATES = ("narthex-core", "narthex-macros", "narthex", "narthex-tools")

#: The registry the crates go to, and the endpoint that answers whether a
#: version is already there: re-running a half-finished release must finish it,
#: not fail on its own earlier success.
CRATES_IO = "https://crates.io"

#: crates.io asks every client to identify itself.
USER_AGENT = "narthex-release (https://github.com/Archont561/narthex)"

#: How long the index may lag behind a publish. Each attempt is a fresh
#: `cargo publish`; the pause is index replication, which no retry can hurry.
PUBLISH_ATTEMPTS = 6
PUBLISH_PAUSE_SECONDS = 20

#: What cargo says when a requirement cannot be resolved because the registry
#: has not caught up. Anything else -- a refused token, a missing manifest
#: field -- is a real failure and is not worth retrying.
INDEX_LAG = ("failed to select a version", "no matching package", "did not match any packages")


def _required_env(name: str) -> str:
    """Return one required GitHub Actions input or stop with an actionable error."""
    value = os.environ.get(name, "")
    if not value:
        raise SystemExit(f"{name} must be set")
    return value


#: How many trailing output lines a failed command turns into annotations. The
#: annotation list is what a reviewer sees next to the commit, and the step log
#: is not fetchable from every environment that reads a failure; the tail is
#: enough to say which command refused and why, and a whole log is not.
ANNOTATION_TAIL = 12


def _annotate(title: str, lines: list[str]) -> None:
    """Emit one ``::error::`` per line under GitHub Actions; nothing locally."""
    if not os.environ.get("GITHUB_ACTIONS"):
        return
    for line in [line for line in lines if line.strip()][-ANNOTATION_TAIL:]:
        print(f"::error title={title}::{line}", flush=True)


def _run(command: list[str], *, cwd: Path = ROOT, title: str = "workflow-task") -> subprocess.CompletedProcess[str]:
    """Run a program in the checkout, forwarding its output and exit status.

    The output is teed rather than inherited so a failure can travel two ways:
    the step log keeps the whole of it as it arrives, and the tail of it becomes
    ``::error::`` annotations, which is where a refused command stays readable
    after the run.
    """
    process = subprocess.Popen(
        command,
        cwd=cwd,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        bufsize=1,
    )
    tail: list[str] = []
    for line in process.stdout or ():
        sys.stdout.write(line)
        sys.stdout.flush()
        tail.append(line.rstrip("\n"))
        if len(tail) > ANNOTATION_TAIL:
            tail.pop(0)
    returncode = process.wait()
    if returncode:
        _annotate(title, tail)
        raise SystemExit(returncode)
    return subprocess.CompletedProcess(command, returncode, None, None)


def _run_quietly(command: list[str], *, cwd: Path = ROOT) -> subprocess.CompletedProcess[str]:
    """Run a probe whose failure is handled by its caller."""
    return subprocess.run(command, cwd=cwd, check=False, capture_output=True, text=True)


def _report(kind: str, message: str) -> None:
    """Surface one line as a GitHub Actions annotation, so a failed step says why."""
    if os.environ.get("GITHUB_ACTIONS"):
        print(f"::{kind} title=workflow-python-compatibility::{message}", flush=True)


def ci_python_compatibility() -> None:
    """Check the selected matrix interpreter, then run every repository test suite."""
    _report("notice", f"python {sys.version.split()[0]}, PYTHONPATH={os.environ.get('PYTHONPATH')}")
    try:
        expected = _required_env("EXPECTED_PYTHON").split(".")
        if len(expected) != 2 or not all(part.isdecimal() for part in expected):
            raise SystemExit(f"EXPECTED_PYTHON must be MAJOR.MINOR, found {'.'.join(expected)!r}")
        expected_version = (int(expected[0]), int(expected[1]))
        actual_version = sys.version_info[:2]
        print(sys.version, flush=True)
        if actual_version != expected_version:
            raise SystemExit(f"Pixi selected Python {actual_version}, expected {expected_version}")

        suites: list[tuple[str, Path, list[str]]] = [
            ("runtime package tests", ROOT / "packages" / "narthex", ["-m", "pytest"]),
            ("tools package tests", ROOT / "packages" / "narthex-tools", ["-m", "pytest"]),
            ("invoice example tests", ROOT / "examples", ["-m", "pytest", "invoice-py"]),
            ("wrapper example tests", ROOT / "examples", ["-m", "pytest", "wrapper"]),
            (
                "repository automation tests",
                ROOT,
                ["-m", "pytest", "tools/tests", "--ignore=tools/tests/test_isolock_storage.py"],
            ),
            ("local Isolock storage tests", ROOT, ["-m", "pytest", "tools/tests/test_isolock_storage.py"]),
        ]
        for name, working_directory, arguments in suites:
            print(f"\n=== {name} ===", flush=True)
            try:
                _run([sys.executable, *arguments], cwd=working_directory, title=name)
            except SystemExit as failed:
                # The annotation carries the suite's own tail: which test failed,
                # in its own words, is the part a log-less reader needs.
                _report("error", f"{name} failed with exit code {failed.code}")
                raise
    except SystemExit as exc:
        if isinstance(exc.code, str):
            _report("error", exc.code)
        raise


def release_check_ancestry() -> None:
    """Require the tagged commit to be reachable from the configured default branch."""
    release_sha = _required_env("RELEASE_SHA")
    default_branch = _required_env("DEFAULT_BRANCH")
    if default_branch.startswith("-") or ".." in default_branch or "\\" in default_branch:
        raise SystemExit(f"Refusing invalid default branch name: {default_branch!r}")

    remote_ref = f"refs/remotes/origin/{default_branch}"
    source_ref = f"+refs/heads/{default_branch}:{remote_ref}"
    _run(["git", "fetch", "--no-tags", "origin", source_ref])
    result = _run_quietly(["git", "merge-base", "--is-ancestor", release_sha, remote_ref])
    if result.returncode:
        raise SystemExit(f"Release commit {release_sha} is not reachable from {default_branch}")


def release_clean_artifacts() -> None:
    """Remove stale package distributions before a tagged build."""
    for relative_path in ("packages/narthex/dist", "packages/narthex-tools/dist", "dist"):
        path = ROOT / relative_path
        if path.is_symlink() or path.is_file():
            path.unlink(missing_ok=True)
        elif path.exists():
            shutil.rmtree(path)


def release_stage_artifacts() -> None:
    """Copy the four freshly built package distributions into the release staging directory."""
    package_directories = (ROOT / "packages" / "narthex" / "dist", ROOT / "packages" / "narthex-tools" / "dist")
    distributions: list[Path] = []
    for package_directory in package_directories:
        files = sorted(path for path in package_directory.iterdir() if path.is_file()) if package_directory.is_dir() else []
        if not files:
            raise SystemExit(f"No built distributions found in {package_directory.relative_to(ROOT)}")
        distributions.extend(files)

    destination = ROOT / "dist"
    destination.mkdir(parents=True, exist_ok=True)
    for distribution in distributions:
        shutil.copy2(distribution, destination / distribution.name)
    print(f"Staged {len(distributions)} package distributions in dist/")


def release_create_github_release() -> None:
    """Create or refresh the tagged GitHub Release from the downloaded release notes."""
    tag = _required_env("RELEASE_TAG")
    notes = ROOT / "release-notes" / "RELEASE_NOTES.md"
    if not notes.is_file():
        raise SystemExit(f"Release notes are missing: {notes}")

    view = _run_quietly(["gh", "release", "view", tag])
    if view.returncode == 0:
        command = ["gh", "release", "edit", tag, "--title", tag, "--notes-file", str(notes)]
    else:
        command = ["gh", "release", "create", tag, "--title", tag, "--notes-file", str(notes), "--verify-tag"]
    _run(command)


def _workspace_version() -> str:
    """The version every crate in the workspace carries, read where it is pinned."""
    manifest = tomllib.loads((ROOT / "Cargo.toml").read_text(encoding="utf-8"))
    try:
        return str(manifest["workspace"]["package"]["version"])
    except KeyError as error:
        raise SystemExit(f"Cargo.toml has no [workspace.package] version: {error}") from error


def _crates_io_status(path: str) -> int:
    """GET one crates.io path and answer its status code (the URL is a constant here)."""
    url = f"{CRATES_IO}{path}"  # a fixed https host, never a caller's string
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=20) as answer:  # noqa: S310
            return int(answer.status)
    except urllib.error.HTTPError as error:
        return int(error.code)
    except urllib.error.URLError as error:
        raise SystemExit(f"crates.io is unreachable: {error}") from error


def _is_published(crate: str, version: str) -> bool:
    """Whether this exact version is already on crates.io."""
    status = _crates_io_status(f"/api/v1/crates/{crate}/{version}")
    if status == 200:
        return True
    if status == 404:
        return False
    raise SystemExit(f"crates.io answered {status} for {crate} {version}; refusing to publish blind")


def _publish(crate: str) -> subprocess.CompletedProcess[str]:
    """Run `cargo publish` for one crate, capturing what it said.

    No `--locked`: publishing resolves the crate's requirements against the
    registry, which is the question a consumer asks, and package verification
    builds outside the workspace where that flag has nothing to assert. The
    commit's own resolution is already pinned by the gate's `rust-lock` leg.
    """
    return subprocess.run(
        ["cargo", "publish", "-p", crate],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )


def _publish_until_indexed(crate: str, version: str) -> None:
    """Publish one crate, retrying only while the registry catches up."""
    for attempt in range(1, PUBLISH_ATTEMPTS + 1):
        done = _publish(crate)
        output = f"{done.stdout or ''}{done.stderr or ''}"
        if done.returncode == 0:
            print(f"published {crate} {version}", flush=True)
            return
        if "already uploaded" in output or "already exists" in output:
            print(f"{crate} {version} was already published", flush=True)
            return
        lagging = any(marker in output for marker in INDEX_LAG)
        if not lagging or attempt == PUBLISH_ATTEMPTS:
            print(output, end="", flush=True)
            raise SystemExit(f"{crate} {version} did not publish (cargo exited {done.returncode})")
        print(
            f"{crate}: the registry has not caught up with its dependency (attempt {attempt}/{PUBLISH_ATTEMPTS}); waiting {PUBLISH_PAUSE_SECONDS}s",
            flush=True,
        )
        time.sleep(PUBLISH_PAUSE_SECONDS)


def crates_publish() -> None:
    """Publish the library crates to crates.io, in dependency order.

    The tag is the release's name and the workspace version is what the crates
    carry; they have to agree before anything leaves the machine, or a release
    called `v0.1.0` would quietly ship `0.2.0` crates. A version already on the
    registry is skipped, so a re-run of an interrupted release finishes it
    instead of failing on the crates the previous attempt got out.
    """
    version = _workspace_version()
    tag = _required_env("RELEASE_TAG")
    if tag.removeprefix("v") != version:
        raise SystemExit(f"the tag {tag} does not name the workspace version {version}; refusing to publish")
    for crate in PUBLISHED_CRATES:
        if _is_published(crate, version):
            print(f"{crate} {version} is already on crates.io", flush=True)
            continue
        _publish_until_indexed(crate, version)


def isolock_preflight() -> None:
    """Validate the Isolock destination before allowing the workflow to publish."""
    default_branch = _required_env("DEFAULT_BRANCH")
    if os.environ.get("GITHUB_REF_NAME") != default_branch:
        raise SystemExit("Isolock publication is allowed only from the repository default branch.")

    config_path = _required_env("STORAGE_CONFIG")
    try:
        with (ROOT / config_path).open("rb") as stream:
            configuration = tomllib.load(stream)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise SystemExit(f"Cannot read Isolock configuration {config_path}: {exc}") from exc

    storage = configuration.get("storage")
    if not isinstance(storage, dict):
        raise SystemExit(f"{config_path} must declare a [storage] table")
    storage_source = storage.get("source")
    storage_ref = storage.get("reference")
    expected_source = f"https://github.com/{_required_env('GITHUB_REPOSITORY')}.git"
    if storage_source != expected_source:
        raise SystemExit(f"Refusing unexpected storage source: {storage_source!r}")
    if storage_ref != "isolock/v1":
        raise SystemExit(f"Refusing unexpected storage reference: {storage_ref!r}")

    _run(["git", "remote", "set-url", "origin", expected_source])
    _run(["git", "config", "user.name", "github-actions[bot]"])
    _run(["git", "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com"])
    print(f"Publishing to {expected_source} at refs/heads/{storage_ref}")
    _run(["isolock", "config", "check", "--config", config_path])


def isolock_publish_payloads() -> None:
    """Acquire and publish only the exact reviewed selections in the tracked manifest."""
    config_path = _required_env("ISOLOCK_CONFIG")
    manifest = _required_env("ISOLOCK_MANIFEST")
    registry = _required_env("ISOLOCK_REGISTRY")
    generic_source = _required_env("ISOLOCK_GENERIC_SOURCE")
    packages = _required_env("ISOLOCK_PACKAGES").split()

    if not (ROOT / manifest).is_file():
        raise SystemExit("Reviewed manifest does not exist.")
    _run(["git", "ls-files", "--error-unmatch", "--", manifest])
    if not packages:
        raise SystemExit("Provide at least one exact NAME==VERSION selection.")
    for package in packages:
        if package.count("==") != 1 or package.startswith("-"):
            raise SystemExit(f"Invalid package selection: {package!r}")

    ingest_args = ["isolock", "ingest", "--config", config_path, "--manifest", manifest, "--registry", registry]
    if generic_source == "workspace":
        if registry != "generic":
            raise SystemExit("Workspace originals are supported only for the generic registry.")
        ingest_args.extend(["--artifacts", "."])
    elif generic_source == "download":
        ingest_args.append("--download")
    else:
        raise SystemExit(f"Unsupported generic source: {generic_source!r}")

    _run([*ingest_args, "--", *packages], title="isolock-publish-payloads")
    _run(
        [
            "isolock",
            "push",
            "--config",
            config_path,
            "--manifest",
            manifest,
            "--registry",
            registry,
            "--remote",
            "origin",
            "--",
            *packages,
        ],
        title="isolock-publish-payloads",
    )


def isolock_publish_profile() -> None:
    """Verify the committed plan and publish its locked profile to the storage ref."""
    config_path = _required_env("ISOLOCK_CONFIG")
    profile = _required_env("ISOLOCK_PROFILE")
    platform = _required_env("ISOLOCK_PLATFORM")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", profile) or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", platform):
        raise SystemExit("Isolock profile and platform must be lowercase identifiers.")

    plan_file = f".isolock/plans/{profile}-{platform}.lock"
    if not (ROOT / plan_file).is_file() or _run_quietly(["git", "ls-files", "--error-unmatch", "--", plan_file]).returncode:
        raise SystemExit(
            f"No tracked reviewed Isolock plan exists at {plan_file}. Publish its reviewed payloads, "
            "generate the plan, and commit it before profile publication."
        )
    if _run_quietly(["git", "ls-remote", "--exit-code", "origin", "refs/heads/isolock/v1"]).returncode:
        raise SystemExit("No isolock/v1 storage ref exists yet; publish reviewed payloads first.")

    manifest_file = ROOT / ".isolock" / "seeds" / f"{profile}-{platform}.manifest"
    if not manifest_file.is_file():
        _run(["isolock", "seed-manifest", "--config", config_path, "--profile", profile, "--platform", platform])
    if not manifest_file.is_file():
        raise SystemExit(f"Isolock did not write the seed manifest: {manifest_file.relative_to(ROOT)}")

    manifest_digest = ""
    for line in manifest_file.read_text(encoding="utf-8").splitlines():
        fields = line.split()
        if len(fields) >= 3 and fields[0] == "manifest":
            manifest_digest = fields[2]
            break
    if not manifest_digest:
        raise SystemExit(f"No manifest digest found in {manifest_file.relative_to(ROOT)}")

    fetch = ["isolock", "fetch", "--config", config_path, "--profile", profile, "--platform", platform]
    selected_fetch = _run_quietly([*fetch, "--manifest", manifest_digest])
    if selected_fetch.returncode:
        _run(fetch, title="isolock-publish-profile")
    else:
        print(selected_fetch.stdout, end="")
        print(selected_fetch.stderr, end="", file=sys.stderr)

    _run(
        ["isolock", "plan", "--config", config_path, "--profile", profile, "--platform", platform, "--ci"],
        title="isolock-publish-profile",
    )
    _run(
        ["isolock", "push", "--config", config_path, "--profile", profile, "--platform", platform, "--remote", "origin"],
        title="isolock-publish-profile",
    )


def _commit_paths(paths: list[str], message: str, *, label: str) -> None:
    """Commit what a networked solve wrote and push it back to the branch the run came from.

    The artifact channel is not fetchable from every consumer of this repository, so
    the workflow commits the resolved output to the branch it ran on instead, where the
    pull request reviews it exactly where it lands.
    """
    status = _run_quietly(["git", "status", "--porcelain", "--", *paths])
    if not status.stdout.strip():
        print(f"{label} already matches the branch")
        return
    branch = os.environ.get("GITHUB_HEAD_REF") or os.environ.get("GITHUB_REF_NAME")
    if not branch:
        raise SystemExit(f"No branch to write {label} back to (GITHUB_HEAD_REF/GITHUB_REF_NAME unset)")
    _run(["git", "config", "user.name", "github-actions[bot]"])
    _run(["git", "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com"])
    _run(["git", "add", "-A", "--", *paths])
    _run(["git", "commit", "-m", message])
    _run(["git", "push", "origin", f"HEAD:{branch}"])
    print(f"{label} written back to {branch}")


def _commit_lock(lock: str, message: str) -> None:
    """Commit the lockfile a solve rewrote, when it changed anything."""
    if not (ROOT / lock).is_file():
        raise SystemExit(f"{lock} is missing after the solve")
    _commit_paths([lock], message, label=lock)


def _plan_digest(plan: Path) -> str:
    """The content address Isolock names a plan by: its canonical form, sorted and compact."""
    canonical = json.dumps(json.loads(plan.read_text(encoding="utf-8")), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


#: The identity a manifest record is published under: a Conda or wheel build is
#: part of what the bytes are, so two builds of one version are two records.
def _record_key(record: dict[str, str]) -> tuple[str, ...]:
    return (record["registry"], record["name"], record["version"], str(record.get("filename")))


def isolock_refresh_plan() -> None:
    """Re-derive every profile's plan and the manifests from the locks, and commit them.

    None of it is hand-written: a plan is a function of the locks the tree
    carries, and the manifests are `ingest-pins` over those plans, so all of it
    goes stale the moment a lock moves. Deriving needs the resolved closure,
    which only a networked runner has -- hence the write-back. Isolock writes a
    plan object beside each plan; the ones the new plans superseded are dropped
    here, so the reviewed diff carries exactly the live plans.

    The manifests hold the union of the profiles' closures, because publication
    is per exact pin: filling the store from the union means each profile's plan
    finds every member of its own closure already published. A pin two profiles
    spell differently is a configuration bug, not a merge order to pick, so it
    aborts instead.
    """
    config_path = _required_env("ISOLOCK_CONFIG")
    profiles = _required_env("ISOLOCK_PROFILES").split()
    platform = _required_env("ISOLOCK_PLATFORM")
    if not profiles:
        raise SystemExit("ISOLOCK_PROFILES names no profile to derive")

    plans: list[Path] = []
    for profile in profiles:
        _run(
            ["isolock", "plan", "--config", config_path, "--profile", profile, "--platform", platform],
            title=f"isolock-plan-{profile}",
        )
        plan_file = ROOT / ".isolock" / "plans" / f"{profile}-{platform}.lock"
        if not plan_file.is_file():
            raise SystemExit(f"Isolock did not write the plan: {plan_file.relative_to(ROOT)}")
        plans.append(plan_file)

    for derived_name, flags in (("isolock.ingest.json", ()), ("isolock.inputs.json", ("--inputs",))):
        merged: dict[tuple[str, ...], object] = {}
        for profile in profiles:
            derived = _run_quietly(
                [
                    "isolock",
                    "ingest-pins",
                    "--config",
                    config_path,
                    "--profile",
                    profile,
                    "--platform",
                    platform,
                    *flags,
                    "--manifest-only",
                ]
            )
            if derived.returncode:
                _annotate("isolock-plan", (derived.stdout + derived.stderr).splitlines())
                raise SystemExit(derived.returncode)
            for record in json.loads(derived.stdout)["artifacts"]:
                key = _record_key(record)
                if key in merged and merged[key] != record:
                    raise SystemExit(f"two profiles pin {key[0]}/{key[1]}=={key[2]} {key[3]} to different digests")
                merged[key] = record
        manifest = {"schema-version": 1, "artifacts": [merged[key] for key in sorted(merged)]}
        (ROOT / derived_name).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    objects = plans[0].parent / "objects"
    objects.mkdir(parents=True, exist_ok=True)
    live = {f"{_plan_digest(plan)}.json" for plan in plans}
    for stale in objects.glob("*.json"):
        if stale.name not in live:
            stale.unlink()

    _commit_paths(
        [".isolock/plans", "isolock.ingest.json", "isolock.inputs.json"],
        "build(isolock): re-plan and re-derive the pinned manifest",
        label="the plan",
    )


def cargo_lock_commit() -> None:
    """Commit and push Cargo.lock when resolution changed it: the lock workflow's write-back."""
    _commit_lock("Cargo.lock", "build(rust): resolve and commit Cargo.lock")


def pixi_lock_commit() -> None:
    """Commit and push pixi.lock when the solve changed it: the channel's write-back.

    Every other workflow runs `pixi run --locked`, which by definition cannot name a
    dependency the committed lock does not already carry -- so a pin moving forward
    (the airlock CLI, a toolchain) can only be adopted by a workflow that installs
    unlocked and commits what the solve wrote.
    """
    _commit_lock("pixi.lock", "build(pixi): resolve and commit pixi.lock")


def main() -> int:
    """Dispatch named workflow operations for Crossgrain tasks."""
    operations = {
        "ci-python-compatibility": ci_python_compatibility,
        "cargo-lock-commit": cargo_lock_commit,
        "pixi-lock-commit": pixi_lock_commit,
        "isolock-refresh-plan": isolock_refresh_plan,
        "release-check-ancestry": release_check_ancestry,
        "release-clean-artifacts": release_clean_artifacts,
        "release-stage-artifacts": release_stage_artifacts,
        "release-create-github-release": release_create_github_release,
        "crates-publish": crates_publish,
        "isolock-preflight": isolock_preflight,
        "isolock-publish-payloads": isolock_publish_payloads,
        "isolock-publish-profile": isolock_publish_profile,
    }
    if len(sys.argv) != 2 or sys.argv[1] not in operations:
        valid = ", ".join(sorted(operations))
        raise SystemExit(f"usage: python -m narthex_repo.workflow_tasks <operation>; expected one of: {valid}")
    try:
        operations[sys.argv[1]]()
    except SystemExit as requested:
        # A refused input is a one-line message, printed to stderr where a step
        # log would be read; the annotation is where the failure is read instead.
        if isinstance(requested.code, str) and requested.code:
            _annotate(sys.argv[1], [requested.code])
        raise
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
