"""The conda sweep synthesizes conda-meta, then reads grype's answer."""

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
            "filename": "numpy-1.26.4-py311h6431ec5_0.conda",
            "source": "https://prefix.dev/conda-forge/linux-64/numpy-1.26.4-py311h6431ec5_0.conda",
        },
        {
            "registry": "conda",
            "name": "libgcc-ng",
            "version": "13.2.0",
            "sha256": "bb",
            "filename": "libgcc-ng-13.2.0-h80987f9_5.conda",
            "source": "https://repo.anaconda.com/pkgs/main/linux-64/libgcc-ng-13.2.0-h80987f9_5.conda",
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


def test_build_and_subdir_come_from_the_record() -> None:
    numpy = MANIFEST_FIXTURE["artifacts"][0]
    libgcc = MANIFEST_FIXTURE["artifacts"][1]
    assert conda_gate._build_of(numpy) == "py311h6431ec5_0"
    # dashed names survive the right-anchored parse
    assert conda_gate._build_of(libgcc) == "h80987f9_5"
    assert conda_gate._subdir_of(numpy) == "linux-64"
    assert conda_gate._subdir_of({"source": "https://x/noarch/foo-1.0-0.conda"}) == "noarch"
    assert conda_gate._subdir_of({"source": ""}) == "linux-64"


def test_conda_meta_dir_describes_only_conda_records() -> None:
    records = conda_gate._conda_records(MANIFEST_FIXTURE)
    root = conda_gate._conda_meta_dir(records)
    try:
        files = sorted(p.name for p in (root / "conda-meta").iterdir())
        assert files == [
            "libgcc-ng-13.2.0-h80987f9_5.json",
            "numpy-1.26.4-py311h6431ec5_0.json",
        ]
        numpy = (
            json.loads((root / "conda-meta" / files[0]).read_text())
            if False
            else json.loads((root / "conda-meta" / "numpy-1.26.4-py311h6431ec5_0.json").read_text())
        )
        assert numpy["name"] == "numpy"
        assert numpy["version"] == "1.26.4"
        assert numpy["build"] == "py311h6431ec5_0"
        assert numpy["subdir"] == "linux-64"
        assert numpy["sha256"] == "aa"
    finally:
        import shutil

        shutil.rmtree(root, ignore_errors=True)


def test_findings_carry_the_match_type() -> None:
    assert conda_gate._findings(GRYPE_REPORT) == [
        {
            "name": "openssl",
            "version": "3.1.4",
            "cve": "CVE-2026-1",
            "severity": "High",
            "how": "cpe-match",
        }
    ]
    assert conda_gate._line(conda_gate._findings(GRYPE_REPORT)[0]) == ("openssl==3.1.4: CVE-2026-1 [High] via cpe-match")
    assert conda_gate._findings({"matches": []}) == []


def test_clean_sweep_exits_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_manifest(tmp_path)
    monkeypatch.setattr(conda_gate, "MANIFEST_DIR", tmp_path)
    monkeypatch.setattr(conda_gate, "_selftest", lambda: None)
    monkeypatch.setattr(conda_gate, "_run_grype", lambda target: {"matches": []})
    assert conda_gate.main(["audit"]) == 0


def test_a_hit_exits_one_and_names_the_package(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    _write_manifest(tmp_path)
    monkeypatch.setattr(conda_gate, "MANIFEST_DIR", tmp_path)
    monkeypatch.setattr(conda_gate, "_selftest", lambda: None)
    monkeypatch.setattr(conda_gate, "_run_grype", lambda target: GRYPE_REPORT)
    assert conda_gate.main(["audit"]) == 1
    assert "openssl==3.1.4: CVE-2026-1" in capsys.readouterr().out


def test_a_tool_failure_exits_two(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_manifest(tmp_path)
    monkeypatch.setattr(conda_gate, "MANIFEST_DIR", tmp_path)
    monkeypatch.setattr(conda_gate, "_selftest", lambda: None)

    def boom(target: Path) -> dict[str, Any]:
        raise RuntimeError("grype produced no JSON (exit 1)")

    monkeypatch.setattr(conda_gate, "_run_grype", boom)
    assert conda_gate.main(["audit"]) == 2


def test_missing_manifest_exits_127(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(conda_gate, "MANIFEST_DIR", tmp_path)
    assert conda_gate.main(["audit"]) == 127


def test_a_dead_matcher_fails_the_sweep(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Self-test first: a matcher that finds nothing in the control must
    not be allowed to certify a clean closure."""
    _write_manifest(tmp_path)
    monkeypatch.setattr(conda_gate, "MANIFEST_DIR", tmp_path)
    monkeypatch.setattr(conda_gate, "_run_grype", lambda target: {"matches": []})
    assert conda_gate.main(["audit"]) == 2


def test_the_selftest_accepts_a_matching_control(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(conda_gate, "_run_grype", lambda target: GRYPE_REPORT)
    conda_gate._selftest()  # must not raise


def test_an_unexpected_crash_is_annotated_not_silent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """A traceback must survive CI's unreachable job logs as an annotation."""
    _write_manifest(tmp_path)
    monkeypatch.setattr(conda_gate, "MANIFEST_DIR", tmp_path)
    monkeypatch.setattr(conda_gate, "_selftest", lambda: None)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")

    def boom(target: Path) -> dict[str, Any]:
        raise TypeError("unexpected shape")

    monkeypatch.setattr(conda_gate, "_run_grype", boom)
    assert conda_gate.main(["audit"]) == 1
    out = capsys.readouterr().out
    assert "::error title=conda-audit::conda-audit crashed:" in out
    assert "TypeError: unexpected shape" in out


def _write_accepted(tmp_path: Path, review_by: str) -> None:
    (tmp_path / "conda-audit-accepted.json").write_text(
        json.dumps(
            {
                "accepted": [
                    {
                        "package": "openssl",
                        "version": "3.1.4",
                        "cves": ["CVE-2026-1"],
                        "reason": "no fix yet",
                        "review_by": review_by,
                    }
                ]
            }
        )
    )


def test_a_future_dated_acceptance_turns_a_hit_green(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    _write_manifest(tmp_path)
    _write_accepted(tmp_path, review_by="9999-12-31")
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setattr(conda_gate, "MANIFEST_DIR", tmp_path)
    monkeypatch.setattr(conda_gate, "_selftest", lambda: None)
    monkeypatch.setattr(conda_gate, "_run_grype", lambda target: GRYPE_REPORT)
    assert conda_gate.main(["audit"]) == 0
    # the finding is still visible, just not fatal
    assert "openssl==3.1.4: CVE-2026-1" in capsys.readouterr().out
    assert "1 accepted, 0 unaccepted" in summary.read_text()


def test_an_expired_acceptance_fails_again(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A review date in the past re-arms the failure -- nothing is
    accepted forever by accident."""
    _write_manifest(tmp_path)
    _write_accepted(tmp_path, review_by="0001-01-01")
    monkeypatch.setattr(conda_gate, "MANIFEST_DIR", tmp_path)
    monkeypatch.setattr(conda_gate, "_selftest", lambda: None)
    monkeypatch.setattr(conda_gate, "_run_grype", lambda target: GRYPE_REPORT)
    assert conda_gate.main(["audit"]) == 1


def test_a_stale_acceptance_is_reported_not_silently_kept(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_manifest(tmp_path)
    _write_accepted(tmp_path, review_by="9999-12-31")
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setattr(conda_gate, "MANIFEST_DIR", tmp_path)
    monkeypatch.setattr(conda_gate, "_selftest", lambda: None)
    monkeypatch.setattr(conda_gate, "_run_grype", lambda target: {"matches": []})
    assert conda_gate.main(["audit"]) == 0
    assert "stale acceptance" in summary.read_text()


def test_unknown_argument_exits_two() -> None:
    assert conda_gate.main(["sweep"]) == 2
