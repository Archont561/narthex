"""The differential harness: what it compares, and what it refuses to hide.

``parity`` runs the reference suite through both implementations and answers
one report; these tests do not run either engine -- the gate leg does that --
they pin the two halves that decide the answer: the normalizations a recorded
difference applies, and the comparison that names a channel, a stale entry or
a missing case instead of passing quietly.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from narthex_repo import parity

REPOSITORY = Path(__file__).resolve().parents[2]


def artifact(name: str, **channels: Any) -> dict[str, Any]:
    """One side's answer for a case, with the suite's own shape."""
    answer: dict[str, Any] = {
        "name": name,
        "exit_code": 0,
        "records": [],
        "stdout": "ok\n",
        "stderr": "",
        "trace": [],
        "document": {"ir": 1, "kind": "app", "name": "demo"},
    }
    answer.update(channels)
    return answer


def sides(**channels: Any) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Both sides agreeing on one case, except for the channels a test names."""
    want = {"case": artifact("case")}
    got = {"case": artifact("case", **channels)}
    return want, got


def test_strip_locations_drops_the_reflector_keys_at_any_depth() -> None:
    document = {
        "file": "app.py",
        "line": 3,
        "commands": [{"name": "show", "file": "app.py", "line": 9, "source": "def show()"}],
        "help": {"text": "demo", "line": 1},
    }
    assert parity.strip_locations(document) == {
        "commands": [{"name": "show"}],
        "help": {"text": "demo"},
    }


def test_canonical_ignores_key_order_and_spacing() -> None:
    assert parity.canonical({"a": 1, "b": [1, 2]}) == parity.canonical({"b": [1, 2], "a": 1})


def test_a_differing_channel_is_named() -> None:
    want, got = sides(stdout="ok\n\n")
    report = parity.build_report(want, got, [])
    assert report["summary"]["differing"] == ["case"]
    assert report["cases"][0]["differing"] == ["stdout"]
    assert report["summary"]["identical"] == 0


def test_every_channel_agrees_when_nothing_differs() -> None:
    want, got = sides()
    report = parity.build_report(want, got, [])
    assert report["summary"]["identical"] == 1
    assert set(report["cases"][0]["digests"]) == set(parity.CHANNELS)


def test_a_case_one_side_did_not_run_is_named_not_skipped() -> None:
    want = {"case": artifact("case")}
    report = parity.build_report(want, {}, [])
    assert report["summary"]["differing"] == ["case"]
    assert report["cases"][0]["differing"] == ["missing"]


def test_a_recorded_difference_is_applied_and_counted() -> None:
    locations = {"id": "source-locations", "kind": "strip-locations", "channel": "document", "reason": "test"}
    want = {"case": artifact("case", document={"ir": 1, "file": "app.py", "line": 2})}
    got = {"case": artifact("case", document={"ir": 1})}
    report = parity.build_report(want, got, [locations])
    assert report["summary"]["identical"] == 1
    assert report["recorded_differences"][0]["cases"] == 1
    assert report["summary"]["stale_differences"] == []


def test_a_recorded_difference_no_case_needed_is_reported_stale() -> None:
    locations = {"id": "source-locations", "kind": "strip-locations", "channel": "document", "reason": "test"}
    want, got = sides()
    report = parity.build_report(want, got, [locations])
    assert report["summary"]["stale_differences"] == ["source-locations"]


def test_the_report_is_byte_deterministic() -> None:
    want, got = sides()
    first = json.dumps(parity.build_report(want, got, []), indent=2, sort_keys=True)
    second = json.dumps(parity.build_report(want, got, []), indent=2, sort_keys=True)
    assert first == second


def test_the_recorded_differences_file_is_carried_and_well_formed() -> None:
    entries = parity.load_differences(REPOSITORY / "conformance" / "known-differences.json")
    assert entries, "at least one difference is recorded while both implementations exist"
    for entry in entries:
        assert entry["reason"].strip(), f"{entry['id']} carries its reason"


def test_an_unknown_kind_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "differences.json"
    path.write_text(
        json.dumps({"differences": [{"id": "x", "kind": "nonexistent", "channel": "document", "reason": "r"}]}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="unknown kind"):
        parity.load_differences(path)


def test_a_difference_missing_its_reason_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "differences.json"
    path.write_text(
        json.dumps({"differences": [{"id": "x", "kind": "strip-locations", "channel": "document"}]}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="missing reason"):
        parity.load_differences(path)


def test_an_unknown_argument_is_refused() -> None:
    assert parity.main(["nonesuch"]) == 2
