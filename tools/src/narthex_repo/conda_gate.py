"""Sweep the Isolock conda closure with grype, and say so honestly.

pip-audit sees the Python distributions and cargo-audit the committed
``Cargo.lock``; neither sees the conda libraries the profile materializes.
No OSV-shaped database can either: the OSV schema lists fifty-five
ecosystems and conda is not one of them, the GitHub Advisory Database has
no conda ecosystem, and Trivy parses conda but declines to
vulnerability-scan it. What does exist is grype's documented fallback for
conda packages: construct a CPE from the package name and version and
match it against the NVD -- the path Anchore documents for conda and
prefix.dev recommends for pixi environments.

This leg turns the tracked ingest manifest into a CycloneDX SBOM of
``pkg:conda`` purls, runs the pinned grype over it (installed on first
use, the way cargo-audit and cargo-strata are), and fails on any
finding. CPE matching has known limits -- it misses code with no CPE and
can collide on names shared with unrelated products -- so every finding
carries its match type into the annotation, where a human can judge it.

It is the third sweep of the weekly security workflow and, like the other
two, deliberately absent from the gate: advisories land after the pull
requests that pulled the packages in, so a pull request never goes red
for a database entry it did not introduce.

Scope: conda records only. The wheels are Python distributions and belong
to pip-audit's environment sweep; the lockfile inputs are this
repository's own files; the seed binaries are digest-pinned bootstrap
tools with no package metadata to match on.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import traceback
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

#: Repo root: this module lives at tools/src/narthex_repo/.
ROOT = Path(__file__).resolve().parents[3]

#: Tracked closure manifests live here (one per profile/platform).
MANIFEST_DIR = ROOT / ".isolock"

#: The matcher, pinned the way a lock pins a crate; sha256 from the
#: release's own published digest.
GRYPE_VERSION = "0.124.0"
GRYPE_URL = f"https://github.com/anchore/grype/releases/download/v{GRYPE_VERSION}/grype_{GRYPE_VERSION}_linux_amd64.tar.gz"
GRYPE_SHA256 = "eac3d7bfde660dcf286c32da3e470e1dd957fe5fe31bf4b32967587b35fb28fe"
GRYPE_BIN = ROOT / ".isolock" / "bin" / ".grype" / GRYPE_VERSION / "grype"


def _manifests() -> list[Path]:
    return sorted(MANIFEST_DIR.glob("ingest-*.json"))


def _conda_records(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    return [a for a in manifest.get("artifacts", []) if a.get("registry") == "conda"]


def _annotate(lines: list[str]) -> None:
    """Surface findings where CI actually shows them (see rust_gate)."""
    if os.environ.get("GITHUB_ACTIONS") == "true":
        for line in lines:
            print(f"::error title=conda-audit::{line}")


def _fail(message: str, code: int) -> int:
    """Report a handled failure through both channels: stderr and CI."""
    print(message, file=sys.stderr)
    _annotate([message])
    return code


def _summary(line: str) -> None:
    """Also write the outcome to the run page, where anyone can see it."""
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(f"{line}\n")


def _download(url: str) -> bytes:
    # The URL is this module's own https release constant; ruff cannot
    # see through the Request object to check the scheme itself.
    request = urllib.request.Request(url, headers={"User-Agent": "narthex-conda-gate"})  # noqa: S310
    with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310
        blob: bytes = response.read()
    return blob


def _ensure_grype() -> Path:
    """Install the pinned grype on first use, verifying its digest."""
    if GRYPE_BIN.is_file():
        return GRYPE_BIN
    GRYPE_BIN.parent.mkdir(parents=True, exist_ok=True)
    blob = _download(GRYPE_URL)
    digest = hashlib.sha256(blob).hexdigest()
    if digest != GRYPE_SHA256:
        raise ValueError(f"grype download sha256 {digest} != pinned {GRYPE_SHA256}")
    with tempfile.NamedTemporaryFile(suffix=".tar.gz", delete=False) as handle:
        handle.write(blob)
        archive = Path(handle.name)
    try:
        with tarfile.open(archive) as tar:
            member = tar.getmember("grype")
            try:
                tar.extract(member, path=GRYPE_BIN.parent, filter="data")
            except TypeError:  # pragma: no cover - python < 3.12
                tar.extract(member, path=GRYPE_BIN.parent)
    finally:
        archive.unlink(missing_ok=True)
    GRYPE_BIN.chmod(0o755)
    return GRYPE_BIN


def _sbom(records: list[dict[str, Any]]) -> dict[str, Any]:
    """A CycloneDX SBOM of pkg:conda purls -- what grype maps to CPEs."""
    components = [
        {
            "type": "library",
            "name": record["name"],
            "version": record["version"],
            "purl": f"pkg:conda/{record['name']}@{record['version']}",
            "hashes": [{"alg": "SHA-256", "content": record["sha256"]}],
        }
        for record in records
    ]
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "version": 1,
        "metadata": {"tools": [{"name": "narthex-conda-gate"}]},
        "components": components,
    }


def _run_grype(sbom: Path) -> dict[str, Any]:
    """Run the matcher over the SBOM and return its JSON report."""
    grype = _ensure_grype()
    done = subprocess.run(
        [str(grype), f"sbom:{sbom}", "--output", "json", "--quiet"],
        text=True,
        capture_output=True,
        timeout=900,
    )
    try:
        report: dict[str, Any] = json.loads(done.stdout)
    except json.JSONDecodeError:
        tail = (done.stdout + done.stderr).splitlines()
        raise RuntimeError(f"grype produced no JSON (exit {done.returncode}): {tail[-5:]}") from None
    return report


def _findings(report: dict[str, Any]) -> list[str]:
    """One line per match: package, advisory, severity, and how it matched."""
    lines: list[str] = []
    for match in report.get("matches", []):
        vuln = match.get("vulnerability", {})
        artifact = match.get("artifact", {})
        how = ", ".join(sorted({detail.get("type", "?") for detail in match.get("matchDetails", [])}))
        lines.append(
            f"{artifact.get('name', '?')}=={artifact.get('version', '?')}: {vuln.get('id', '?')} [{vuln.get('severity', '?')}] via {how or '?'}"
        )
    return lines


#: A control old enough to carry published CVEs: conda packages at this
#: version are the documented example of grype's CPE mapping working. If
#: the matcher cannot find these, a clean sweep means nothing.
CONTROL = [{"name": "openssl", "version": "3.0.7", "sha256": "0" * 64}]


def _selftest() -> None:
    """Fail loudly when the matcher stops matching -- a green sweep that
    ingested zero components is the exact false negative this sweep
    exists to prevent."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".cdx.json", delete=False) as handle:
        json.dump(_sbom(CONTROL), handle)
        sbom = Path(handle.name)
    try:
        report = _run_grype(sbom)
    finally:
        sbom.unlink(missing_ok=True)
    if not _findings(report):
        raise RuntimeError("matcher self-test found nothing in openssl 3.0.7 -- conda CPE matching is broken, a clean sweep would be a lie")


def _sweep() -> int:
    manifests = _manifests()
    if not manifests:
        return _fail(f"no ingest manifest under {MANIFEST_DIR}", 127)
    records: list[dict[str, Any]] = []
    for manifest_path in manifests:
        records.extend(_conda_records(json.loads(manifest_path.read_text())))
    if not records:
        return _fail("no conda records to sweep", 127)

    with tempfile.NamedTemporaryFile(mode="w", suffix=".cdx.json", delete=False) as handle:
        json.dump(_sbom(records), handle)
        sbom = Path(handle.name)
    try:
        _selftest()
        report = _run_grype(sbom)
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        return _fail(f"grype failed: {error}", 2)
    finally:
        sbom.unlink(missing_ok=True)

    findings = _findings(report)
    if findings:
        _annotate(findings)
        print("\n".join(findings))
        print(f"{len(findings)} conda finding(s) in {len(records)} packages", file=sys.stderr)
        _summary(f"**conda-audit**: {len(records)} packages, **{len(findings)} findings**")
        return 1
    print(f"{len(records)} conda packages: no known vulnerabilities")
    _summary(f"**conda-audit**: {len(records)} packages, 0 findings (matcher self-test passed)")
    return 0


def main(argv: list[str]) -> int:
    if argv != ["audit"]:
        print("usage: conda_gate.py audit", file=sys.stderr)
        return 2
    try:
        return _sweep()
    except Exception:
        # CI job logs are unreachable from every consumer of this
        # repository; an unannotated traceback would be invisible, so the
        # crash itself becomes the annotation (see rust_gate).
        lines = traceback.format_exc().splitlines()
        _annotate([f"conda-audit crashed: {line}" for line in lines[-10:]])
        print("\n".join(lines), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
