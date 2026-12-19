"""Sweep the Isolock conda closure with grype, and say so honestly.

pip-audit sees the Python distributions and cargo-audit the committed
``Cargo.lock``; neither sees the conda libraries the profile materializes.
No OSV-shaped database can either: the OSV schema lists fifty-five
ecosystems and conda is not one of them, the GitHub Advisory Database has
no conda ecosystem, and Trivy parses conda but declines to
vulnerability-scan it.

What exists is grype cataloging a directory of ``conda-meta/*.json``
files -- the flow prefix.dev recommends for pixi environments. It
matters that the packages are *cataloged* rather than handed over as
purl-only SBOM components: grype matches conda by CPE against the NVD,
and CPEs are generated when syft's cataloger reads conda-meta. A purl
fed in from the outside never gets one, which is how a scan can look
green while having matched nothing. This leg therefore synthesizes the
conda-meta JSONs the tracked ingest manifest already describes (name,
version, build, subdir, sha256), points grype at them, and -- before
trusting any clean answer -- runs the same matcher over a control
package old enough to carry published CVEs that will never be
withdrawn. No match in the control means the sweep fails and says why.

Findings with no fix available upstream -- the common case for conda,
where a fix must first exist as a release -- can be recorded in
``conda-audit-accepted.json`` with a reason and a ``review_by`` date.
Accepted findings stay in the run-page summary but do not fail the job;
once the date passes the acceptance stops working and the sweep goes red
again, so nothing can be accepted forever by accident.

Findings with no fix available upstream -- the common case for conda,
where a fix must first exist as a release -- can be recorded in
``conda-audit-accepted.json`` with a reason and a ``review_by`` date.
Accepted findings stay in the run-page summary but do not fail the job;
once the date passes the acceptance stops working and the sweep goes red
again, so nothing can be accepted forever by accident.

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
import shutil
import subprocess
import sys
import tarfile
import tempfile
import traceback
import urllib.error
import urllib.request
from datetime import date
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

#: A control old enough to carry published CVEs: conda packages at this
#: version are the documented example of grype's CPE mapping working. If
#: the matcher cannot find these, a clean sweep means nothing.
CONTROL = [
    {
        "name": "openssl",
        "version": "3.0.7",
        "filename": "openssl-3.0.7-h596c11e_0.conda",
        "source": "https://repo.anaconda.com/pkgs/main/linux-64/openssl-3.0.7-h596c11e_0.conda",
        "sha256": "0" * 64,
    }
]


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


def _build_of(record: dict[str, Any]) -> str:
    """The conda build string from the package filename (name-ver-build)."""
    filename = record.get("filename") or ""
    stem = filename.removesuffix(".conda").removesuffix(".tar.bz2")
    parts = stem.rsplit("-", 2)
    return parts[2] if len(parts) == 3 else "0"


def _subdir_of(record: dict[str, Any]) -> str:
    """The channel subdir (linux-64, noarch, ...) from the source URL."""
    parts = (record.get("source") or "").split("/")
    for part in parts:
        if part in {"linux-64", "linux-aarch64", "osx-64", "osx-arm64", "win-64", "noarch"}:
            return part
    return "linux-64"


def _conda_meta_dir(records: list[dict[str, Any]]) -> Path:
    """Synthesize the conda-meta JSONs a real environment would carry.

    This is what makes the packages *catalogable*: syft's conda-meta
    cataloger reads these files, assigns the conda package type, and
    generates the CPEs the NVD matcher needs. Handing grype purl-only
    components instead skips that step entirely.
    """
    root = Path(tempfile.mkdtemp(prefix="narthex-conda-meta-"))
    meta = root / "conda-meta"
    meta.mkdir()
    for record in records:
        build = _build_of(record)
        document = {
            "name": record["name"],
            "version": record["version"],
            "build": build,
            "build_number": 0,
            "subdir": _subdir_of(record),
            "sha256": record["sha256"],
        }
        target = meta / f"{record['name']}-{record['version']}-{build}.json"
        target.write_text(json.dumps(document))
    return root


def _run_grype(target: Path) -> dict[str, Any]:
    """Run the matcher over a directory and return its JSON report."""
    grype = _ensure_grype()
    done = subprocess.run(
        [str(grype), f"dir:{target}", "--output", "json", "--quiet"],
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


def _findings(report: dict[str, Any]) -> list[dict[str, str]]:
    """One record per match: package, advisory, severity, and how it matched."""
    found: list[dict[str, str]] = []
    for match in report.get("matches", []):
        vuln = match.get("vulnerability", {})
        artifact = match.get("artifact", {})
        how = ", ".join(sorted({detail.get("type", "?") for detail in match.get("matchDetails", [])}))
        found.append(
            {
                "name": str(artifact.get("name", "?")),
                "version": str(artifact.get("version", "?")),
                "cve": str(vuln.get("id", "?")),
                "severity": str(vuln.get("severity", "?")),
                "how": how or "?",
            }
        )
    return found


def _line(finding: dict[str, str]) -> str:
    return f"{finding['name']}=={finding['version']}: {finding['cve']} [{finding['severity']}] via {finding['how']}"


def _accepted() -> dict[tuple[str, str], dict[str, Any]]:
    """(package, cve) -> acceptance entry from the tracked file, if any."""
    path = MANIFEST_DIR / "conda-audit-accepted.json"
    if not path.is_file():
        return {}
    entries: dict[tuple[str, str], dict[str, Any]] = {}
    for entry in json.loads(path.read_text()).get("accepted", []):
        for cve in entry.get("cves", []):
            entries[(str(entry.get("package")), str(cve))] = entry
    return entries


def _is_accepted(finding: dict[str, str], entries: dict[tuple[str, str], dict[str, Any]]) -> bool:
    """Accepted means recorded AND not past its review date."""
    entry = entries.get((finding["name"], finding["cve"]))
    if entry is None:
        return False
    return str(entry.get("review_by", "0000-00-00")) >= date.today().isoformat()


def _stale_acceptances(findings: list[dict[str, str]], entries: dict[tuple[str, str], dict[str, Any]]) -> list[str]:
    """Entries whose advisory no longer fires -- room to tidy up."""
    live = {(f["name"], f["cve"]) for f in findings}
    return sorted(f"{name} {cve}" for (name, cve) in entries if (name, cve) not in live)


def _selftest() -> None:
    """Fail loudly when the matcher stops matching -- a green sweep that
    ingested zero components is the exact false negative this sweep
    exists to prevent."""
    root = _conda_meta_dir(CONTROL)
    try:
        report = _run_grype(root)
    finally:
        shutil.rmtree(root, ignore_errors=True)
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

    root = _conda_meta_dir(records)
    try:
        _selftest()
        report = _run_grype(root)
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        return _fail(f"grype failed: {error}", 2)
    finally:
        shutil.rmtree(root, ignore_errors=True)

    findings = _findings(report)
    entries = _accepted()
    accepted = [f for f in findings if _is_accepted(f, entries)]
    unaccepted = [f for f in findings if not _is_accepted(f, entries)]
    stale = _stale_acceptances(findings, entries)

    lines = [_line(f) for f in findings]
    if lines:
        print("\n".join(lines))
    if unaccepted:
        _annotate([_line(f) for f in unaccepted])
        print(
            f"{len(unaccepted)} unaccepted conda finding(s) in {len(records)} packages",
            file=sys.stderr,
        )
        _summary(f"**conda-audit**: {len(records)} packages, {len(findings)} findings -- **{len(unaccepted)} unaccepted**, {len(accepted)} accepted")
        return 1
    if findings:
        print(
            f"{len(findings)} conda finding(s), all accepted with a future review date",
            file=sys.stderr,
        )
    else:
        print(f"{len(records)} conda packages: no known vulnerabilities")
    summary = (
        f"**conda-audit**: {len(records)} packages, {len(findings)} findings -- {len(accepted)} accepted, 0 unaccepted (matcher self-test passed)"
    )
    if stale:
        summary += f"; {len(stale)} stale acceptance(s): " + ", ".join(stale)
        print(f"stale acceptance(s): {', '.join(stale)}", file=sys.stderr)
    _summary(summary)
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
