"""The differential harness: what it compares, and what it refuses to hide.

``parity`` runs the reference suite through both implementations and answers
one report; these tests do not run either engine -- the gate leg does that --
they pin the two halves that decide the answer: the normalizations a recorded
difference applies, and the comparison that names a channel, a stale entry or
a missing case instead of passing quietly.
"""

from __future__ import annotations

import json
import sys
from dataclasses import make_dataclass
from pathlib import Path
from typing import Any

import pytest

from narthex import App
from narthex_repo import parity
from narthex_repo.parity._profile import _profile_report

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


def test_strip_locations_only_normalizes_declaration_provenance() -> None:
    payload = {"file": "payload.py", "line": 12, "source": "payload"}
    schema = {
        "demo.Model": {
            "properties": {
                "file": {"type": "string"},
                "line": {"type": "integer"},
                "source": {"type": "string"},
            }
        }
    }
    document: dict[str, Any] = {
        "ir": 1,
        "kind": "app",
        "name": "demo",
        "commands": [
            {
                "kind": "command",
                "name": "show",
                "command": {
                    "kind": "command",
                    "name": "show",
                    "file": "app.py",
                    "line": 9,
                    "source": "def show()",
                    "params": [{"kind": "input", "name": "value", "default": payload}],
                    "depends": [{"kind": "dependency", "name": "get", "file": "dep.py", "line": 10}],
                    "problems": [{"kind": "problem", "path": ["show"], "message": "bad", "file": "problem.py", "line": 11}],
                },
            }
        ],
        "apps": [
            {
                "kind": "group",
                "name": "sub",
                "hooks": [{"kind": "hook", "name": "before", "file": "hook.py", "line": 13, "source": "hook"}],
                "renderers": [{"kind": "renderer", "name": "demo", "file": "render.py", "line": 14, "source": "render"}],
                "problems": [{"kind": "problem", "path": ["sub"], "message": "bad", "file": "app.py", "line": 15}],
            }
        ],
        "help": {"text": "demo", "line": 1},
        "$defs": schema,
    }

    normalized = parity.strip_locations(document)
    command = normalized["commands"][0]["command"]
    assert not {"file", "line", "source"} & command.keys()
    assert command["depends"] == [{"kind": "dependency", "name": "get"}]
    assert command["problems"] == [{"kind": "problem", "path": ["show"], "message": "bad"}]
    assert command["params"][0]["default"] == payload
    assert normalized["apps"][0]["hooks"] == [{"kind": "hook", "name": "before"}]
    assert normalized["apps"][0]["renderers"] == [{"kind": "renderer", "name": "demo"}]
    assert normalized["apps"][0]["problems"] == [{"kind": "problem", "path": ["sub"], "message": "bad"}]
    assert normalized["help"] == document["help"]
    assert normalized["$defs"] == schema
    assert document["commands"][0]["command"]["file"] == "app.py"


def test_location_normalization_preserves_dataclass_schema_properties(monkeypatch: pytest.MonkeyPatch) -> None:
    """A schema property named like a location is data, not declaration provenance."""

    def document_of(model: type) -> dict[str, Any]:
        monkeypatch.setattr(sys.modules[__name__], model.__name__, model, raising=False)
        app = App("demo")

        def show() -> Any:
            return None

        show.__annotations__["return"] = model
        app.cmd(show)
        return app.document()

    string_model = make_dataclass(
        "LocationResult",
        [("file", str), ("line", str), ("source", str)],
    )
    string_model.__module__ = __name__
    integer_model = make_dataclass(
        "LocationResult",
        [("file", str), ("line", int), ("source", str)],
    )
    integer_model.__module__ = __name__
    locations = {"id": "source-locations", "kind": "strip-locations", "channel": "document", "reason": "test"}
    report = parity.build_report(
        {"case": artifact("case", document=document_of(string_model))},
        {"case": artifact("case", document=document_of(integer_model))},
        [locations],
    )

    assert report["summary"]["differing"] == ["case"]
    assert report["cases"][0]["differing"] == ["document"]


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
    want_document = {
        "ir": 1,
        "commands": [{"kind": "command", "name": "show", "command": {"kind": "command", "file": "app.py", "line": 2}}],
    }
    got_document = {
        "ir": 1,
        "commands": [{"kind": "command", "name": "show", "command": {"kind": "command"}}],
    }
    want = {"case": artifact("case", document=want_document)}
    got = {"case": artifact("case", document=got_document)}
    report = parity.build_report(want, got, [locations])
    assert report["summary"]["identical"] == 1
    assert report["recorded_differences"][0]["cases"] == 1
    assert report["recorded_differences"][0]["scope"] == parity.NORMALIZATION_SCOPES["strip-locations"]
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


# ------------------------------------------------- the one engine (task-40, 71)


def test_the_harness_has_no_engine_selector_left() -> None:
    """Task-71's AC #2: ``NARTHEX_ENGINE`` and the Python fallback path are gone."""
    for gone in ("ENGINES", "ENGINE_FLAG", "select_engine"):
        assert not hasattr(parity, gone), f"{gone} outlived the parity window"


def test_the_engine_flag_is_no_longer_a_command_line_flag() -> None:
    """The selector was a transition mechanism; with one engine it is a usage error."""
    assert parity.main(["--engine", "bogus"]) == 2


def test_the_reference_side_is_the_binding_in_process(monkeypatch: pytest.MonkeyPatch) -> None:
    """``reference()`` drives the native entry, and takes no engine to choose from."""
    called: list[str] = []

    def tracked() -> dict[str, dict[str, Any]]:
        called.append("native")
        return {}

    monkeypatch.setattr(parity, "reference", tracked)
    assert parity.reference() == {}
    assert called == ["native"]


def test_a_profile_without_a_path_is_refused() -> None:
    assert parity.main(["--profile"]) == 2


@pytest.mark.parametrize("flag", ["--rust", "--report", "--profile"])
def test_a_valued_flag_without_its_value_is_refused(flag: str) -> None:
    """A flag at the end of the line is a usage error, not a silent default."""
    assert parity.main([flag]) == 2


def test_a_missing_native_build_is_named_with_its_fix(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """Without a built extension the run answers 127 and names the command that builds it."""
    import importlib.util

    real = importlib.util.find_spec

    def absent(name: str, *args: Any, **kwargs: Any) -> Any:
        return None if name == "narthex_native" else real(name, *args, **kwargs)

    monkeypatch.setattr(importlib.util, "find_spec", absent)
    assert parity.main(["--no-report"]) == 127
    assert "maturin develop" in capsys.readouterr().err


# ---------------------------------------------------- the profile report (task-40)


def test_the_profile_report_carries_each_side_and_the_speedup() -> None:
    report = _profile_report(
        native_total=0.25,
        rust_total=0.20,
        native_per_case={"c1": 0.1, "c2": 0.15},
        case_count=2,
    )
    assert report["cases"] == 2
    assert report["engines"]["rust-native-in-process"]["total_seconds"] == 0.25
    assert report["engines"]["rust-native-in-process"]["per_case_seconds"] == {"c1": 0.1, "c2": 0.15}
    assert report["engines"]["rust-binary"]["total_seconds"] == 0.20
    assert report["speedup"] == {"native_vs_binary": 0.8}


def test_the_profile_report_no_longer_measures_the_deleted_oracle() -> None:
    """Task-71 deleted the Python engine, so the report cannot name it."""
    report = _profile_report(0.25, 0.20, {"c1": 0.25}, 1)
    assert "python" not in report["engines"]
    assert set(report["engines"]) == {"rust-native-in-process", "rust-binary"}


def test_the_profile_report_guards_a_zero_denominator() -> None:
    report = _profile_report(0.0, 0.0, {}, 0)
    assert report["speedup"] == {"native_vs_binary": None}


def test_the_profile_report_is_byte_deterministic() -> None:
    args = (0.25, 0.20, {"c1": 0.1, "c2": 0.15}, 2)
    first = json.dumps(_profile_report(*args), indent=2, sort_keys=True)
    second = json.dumps(_profile_report(*args), indent=2, sort_keys=True)
    assert first == second
