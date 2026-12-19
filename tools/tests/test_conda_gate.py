"""The conda sweep queries what the manifest records, and nothing else."""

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


def _write_manifest(tmp_path: Path) -> None:
    (tmp_path / "ingest-dev-linux-64.json").write_text(json.dumps(MANIFEST_FIXTURE))


def test_only_conda_records_become_queries(tmp_path: Path) -> None:
    records = conda_gate._conda_records(MANIFEST_FIXTURE)
    assert [r["name"] for r in records] == ["numpy", "openssl"]
    queries = conda_gate._queries(records)
    assert queries == [
        {"package": {"name": "numpy", "ecosystem": "conda"}, "version": "1.26.4"},
        {"package": {"name": "openssl", "ecosystem": "conda"}, "version": "3.1.4"},
    ]


def test_batches_stay_within_the_request_ceiling() -> None:
    batches = conda_gate._batches(list(range(250)), 100)
    assert [len(b) for b in batches] == [100, 100, 50]


def test_clean_sweep_exits_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_manifest(tmp_path)
    monkeypatch.setattr(conda_gate, "MANIFEST_DIR", tmp_path)
    monkeypatch.setattr(
        conda_gate,
        "_post",
        lambda payload: {"results": [{"vulns": []} for _ in payload["queries"]]},
    )
    assert conda_gate.main(["audit"]) == 0


def test_a_hit_exits_one_and_names_the_package(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _write_manifest(tmp_path)
    monkeypatch.setattr(conda_gate, "MANIFEST_DIR", tmp_path)

    def fake_post(payload: dict[str, Any]) -> dict[str, Any]:
        results = []
        for query in payload["queries"]:
            if query["package"]["name"] == "openssl":
                results.append({"vulns": [{"id": "OSV-2026-1"}]})
            else:
                results.append({"vulns": []})
        return {"results": results}

    monkeypatch.setattr(conda_gate, "_post", fake_post)
    assert conda_gate.main(["audit"]) == 1
    assert "openssl==3.1.4: OSV-2026-1" in capsys.readouterr().out


def test_api_failure_exits_two(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_manifest(tmp_path)
    monkeypatch.setattr(conda_gate, "MANIFEST_DIR", tmp_path)
    monkeypatch.setattr("narthex_repo.conda_gate.time.sleep", lambda seconds: None)

    def boom(payload: dict[str, Any]) -> dict[str, Any]:
        raise TimeoutError("osv unreachable")

    monkeypatch.setattr(conda_gate, "_post", boom)
    assert conda_gate.main(["audit"]) == 2


def test_missing_manifest_exits_127(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(conda_gate, "MANIFEST_DIR", tmp_path)
    assert conda_gate.main(["audit"]) == 127


def test_an_unexpected_crash_is_annotated_not_silent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """A traceback must survive CI's unreachable job logs as an annotation."""
    _write_manifest(tmp_path)
    monkeypatch.setattr(conda_gate, "MANIFEST_DIR", tmp_path)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")

    def boom(payload: dict[str, Any]) -> dict[str, Any]:
        raise ValueError("unexpected shape")

    monkeypatch.setattr(conda_gate, "_post", boom)
    assert conda_gate.main(["audit"]) == 1
    out = capsys.readouterr().out
    assert "::error title=conda-audit::conda-audit crashed:" in out
    assert "ValueError: unexpected shape" in out


def test_bare_array_results_are_still_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The older answer shape -- a bare list per query -- must not crash."""
    _write_manifest(tmp_path)
    monkeypatch.setattr(conda_gate, "MANIFEST_DIR", tmp_path)
    monkeypatch.setattr(
        conda_gate,
        "_post",
        lambda payload: {"results": [[] for _ in payload["queries"]]},
    )
    assert conda_gate.main(["audit"]) == 0


def test_null_entries_and_missing_vulns_keys_are_clean(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_manifest(tmp_path)
    monkeypatch.setattr(conda_gate, "MANIFEST_DIR", tmp_path)
    monkeypatch.setattr(
        conda_gate,
        "_post",
        lambda payload: {"results": [None, {"vulns": None}, {}][: len(payload["queries"])] + [{"vulns": []} for _ in payload["queries"][3:]]},
    )
    assert conda_gate.main(["audit"]) == 0


def test_unknown_argument_exits_two() -> None:
    assert conda_gate.main(["sweep"]) == 2
