"""Sweep the Isolock conda closure against the OSV database.

pip-audit sees the Python distributions and cargo-audit the committed
``Cargo.lock``; neither sees the conda libraries the profile materializes
-- the Linux packages behind ``pixi.lock`` whose only durable record is
the tracked ingest manifest. This leg reads that manifest, asks OSV's
conda ecosystem about each package and version in batched querybatch
calls (the API model pip-audit's family already uses -- a service, not a
pinned binary), and fails on any hit.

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

import json
import os
import sys
import time
import traceback
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

#: Repo root: this module lives at tools/src/narthex_repo/.
ROOT = Path(__file__).resolve().parents[3]

#: Tracked closure manifests live here (one per profile/platform).
MANIFEST_DIR = ROOT / ".isolock"

#: OSV's batched query endpoint.
OSV_QUERYBATCH = "https://api.osv.dev/v1/querybatch"

#: Queries per request; well under the API's ceiling, big enough for one call.
BATCH = 100


def _manifests() -> list[Path]:
    return sorted(MANIFEST_DIR.glob("ingest-*.json"))


def _conda_records(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    return [a for a in manifest.get("artifacts", []) if a.get("registry") == "conda"]


def _queries(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{"package": {"name": r["name"], "ecosystem": "conda"}, "version": r["version"]} for r in records]


def _batches(items: list[Any], size: int) -> list[list[Any]]:
    return [items[i : i + size] for i in range(0, len(items), size)]


def _vulns_of(entry: Any) -> list[dict[str, Any]]:
    """Pull the vulnerability list out of one querybatch result entry.

    The documented shape is an object carrying ``vulns`` (querybatch
    returns ids and modified timestamps only -- no summaries); a bare
    array is tolerated as the older shape of the same answer.
    """
    if isinstance(entry, dict):
        return entry.get("vulns") or []
    return entry or []


def _post(payload: dict[str, Any]) -> dict[str, Any]:
    request = urllib.request.Request(
        OSV_QUERYBATCH,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    # The endpoint is the module's own https constant; ruff cannot see
    # through the Request object to check the scheme itself.
    with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
        data: dict[str, Any] = json.load(response)
    return data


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


def _sweep() -> int:
    manifests = _manifests()
    if not manifests:
        return _fail(f"no ingest manifest under {MANIFEST_DIR}", 127)
    records: list[dict[str, Any]] = []
    for manifest_path in manifests:
        records.extend(_conda_records(json.loads(manifest_path.read_text())))
    if not records:
        return _fail("no conda records to sweep", 127)

    queries = _queries(records)
    results: list[list[dict[str, Any]]] = []
    try:
        for batch in _batches(queries, BATCH):
            # One retry: a lone 400 or reset has proven transient, and the
            # payload itself is identical to one the API has accepted.
            for attempt in (1, 2):
                try:
                    response = _post({"queries": batch})
                    break
                except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError):
                    if attempt == 2:
                        raise
                    time.sleep(2)
            results.extend(_vulns_of(entry) for entry in (response.get("results") or []))
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError) as error:
        return _fail(f"OSV query failed: {error}", 2)

    if len(results) != len(records):
        return _fail(
            f"OSV returned {len(results)} results for {len(records)} queries",
            2,
        )

    findings: list[str] = []
    for record, vulns in zip(records, results, strict=True):
        for vuln in vulns:
            findings.append(f"{record['name']}=={record['version']}: {vuln.get('id', '?')} {vuln.get('summary', '')}".rstrip())
    if findings:
        _annotate(findings)
        print("\n".join(findings))
        print(f"{len(findings)} conda finding(s) in {len(records)} packages", file=sys.stderr)
        return 1
    print(f"{len(records)} conda packages: no known vulnerabilities")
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
