"""The conda sweep builds an SBOM from the manifest, then reads grype's answer."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from narthex_repo import conda_gate

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

MANIFEST_FIXTURE = {
    "artifacts": [
        {
            "registry": "conda",
            "name": "numpy",
            "version": "1.26.4",
            "sha256": "aa",
            "filename": "numpy-1.26.4-py311h....conda",
            "source": "https://prefix.dev/conda-forge/linux-64/numpy-1.26.4-py311h....conda",
        },
        {
            "registry": "conda",
            "name": "openssl",
            "version": "3.1.4",
            "sha256": "bb",
            "filename": "openssl-3.1.4-h....conda",
            "source": "https://repo.anaconda.com/pkgs/main/linux-64/openssl-3.1.4-h....conda",
        },
        {"registry": "pypi", "name": "pip", "version": "24.0"},
        {"registry": "cargo", "name": "heck", "version": "0.5.0"},
        {"registry": "generic", "name": "pixi-toml", "version": "084742469fcb"},
    ]
}

GRYPE_REPORT = {
    "matches": [
        {
            "vulnerability": {"id": "CVE-2026-1", "severity": "High"},
            "artifact": {"name": "openssl", "version": "3.1.4"},
            "matchDetails": [{"type": "cpe-match"}],
        }
    ]
}


def _write_manifest(tmp_path: Path) -> None:
    (tmp_path / "ingest-dev-linux-64.json").write_text(json.dumps(MANIFEST_FIXTURE))


def test_only_conda_records_reach_the_sbom() -> None:
    records = conda_gate._conda_records(MANIFEST_FIXTURE)
    sbom = conda_gate._sbom(records)
    purls = [component["purl"] for component in sbom["components"]]
    assert purls == ["pkg:conda/numpy@1.26.4", "pkg:conda/openssl@3.1.4"]
    assert sbom["bomFormat"] == "CycloneDX"
    assert sbom["components"][0]["hashes"][0]["content"] == "aa"


def test_findings_carry_the_match_type() -> None:
    assert conda_gate._findings(GRYPE_REPORT) == ["openssl==3.1.4: CVE-2026-1 [High] via cpe-match"]
    assert conda_gate._findings({"matches": []}) == []


def test_clean_sweep_exits_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_manifest(tmp_path)
    monkeypatch.setattr(conda_gate, "MANIFEST_DIR", tmp_path)
    monkeypatch.setattr(conda_gate, "_selftest", lambda: None)
    monkeypatch.setattr(conda_gate, "_run_grype", lambda sbom: {"matches": []})
    assert conda_gate.main(["audit"]) == 0


def test_a_hit_exits_one_and_names_the_package(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    _write_manifest(tmp_path)
    monkeypatch.setattr(conda_gate, "MANIFEST_DIR", tmp_path)
    monkeypatch.setattr(conda_gate, "_selftest", lambda: None)
    monkeypatch.setattr(conda_gate, "_run_grype", lambda sbom: GRYPE_REPORT)
    assert conda_gate.main(["audit"]) == 1
    assert "openssl==3.1.4: CVE-2026-1" in capsys.readouterr().out


def test_a_tool_failure_exits_two(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_manifest(tmp_path)
    monkeypatch.setattr(conda_gate, "MANIFEST_DIR", tmp_path)
    monkeypatch.setattr(conda_gate, "_selftest", lambda: None)

    def boom(sbom: Path) -> dict[str, Any]:
        raise RuntimeError("grype produced no JSON (exit 1)")

    monkeypatch.setattr(conda_gate, "_run_grype", boom)
    assert conda_gate.main(["audit"]) == 2


def test_missing_manifest_exits_127(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(conda_gate, "MANIFEST_DIR", tmp_path)
    assert conda_gate.main(["audit"]) == 127


def test_an_unexpected_crash_is_annotated_not_silent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """A traceback must survive CI's unreachable job logs as an annotation."""
    _write_manifest(tmp_path)
    monkeypatch.setattr(conda_gate, "MANIFEST_DIR", tmp_path)
    monkeypatch.setattr(conda_gate, "_selftest", lambda: None)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")

    def boom(sbom: Path) -> dict[str, Any]:
        raise TypeError("unexpected shape")

    monkeypatch.setattr(conda_gate, "_run_grype", boom)
    assert conda_gate.main(["audit"]) == 1
    out = capsys.readouterr().out
    assert "::error title=conda-audit::conda-audit crashed:" in out
    assert "TypeError: unexpected shape" in out


def test_a_dead_matcher_fails_the_sweep(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Self-test first: a matcher that finds nothing in the control must
    not be allowed to certify a clean closure."""
    _write_manifest(tmp_path)
    monkeypatch.setattr(conda_gate, "MANIFEST_DIR", tmp_path)
    monkeypatch.setattr(conda_gate, "_run_grype", lambda sbom: {"matches": []})
    assert conda_gate.main(["audit"]) == 2


def test_the_selftest_accepts_a_matching_control(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(conda_gate, "_run_grype", lambda sbom: GRYPE_REPORT)
    conda_gate._selftest()  # must not raise


def test_unknown_argument_exits_two() -> None:
    assert conda_gate.main(["sweep"]) == 2
