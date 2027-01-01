"""The renderers' fixtures: what the reference writes for every shape it draws (task-33).

Two families under ``crates/narthex-core/tests/fixtures/``, generated from the
Python reference itself:

* ``render/cases.json`` -- one case per renderer answer: ``json_line`` (the
  compact NDJSON document ``runtime/invocation.py`` writes), ``tsv`` (what
  ``output/tsv.py`` gives a pipe, beside the view the engine falls back to),
  ``view``/``table``/``tree`` and the ASCII blocks of ``output/plain.py``;
* ``format/cases.json`` -- the canonical formatters of decision-10: floats
  (``str`` and JSON bytes), moments (RFC 3339, ``Z`` for UTC), durations
  (Go's algorithm, ``1h30m0s`` for 5400s) and display width (the shared
  fixture, measured with Rich's cell table, ambiguous width 1).

Values cross to Rust as JSON with tags for what JSON has no word for::

    {"$moment": "<value.isoformat()>"}   raw ISO, so Rust applies the Z rule
    {"$duration": <nanoseconds>}         Go's own representation
    {"$decimal": "1.50"}                 exact text, never a float
    {"$float": "nan" | "inf" | "-inf"}   JSON has no such number
    {"$bytes": [<int>, ...]}             exact octets

A plain object is a record and a plain array a list; a fixture never uses a
``$``-prefixed key of its own. ``render`` cases carry the tagged input beside
the bytes the reference produced; ``format`` cases carry the input beside the
canonical text (or the error JSON refuses).

Regenerate with::

    python -c "import sys; sys.path.insert(0, 'crates/narthex-core/tests/fixtures'); import render_fixtures; render_fixtures.write_all()"

The freshness test is ``tools/tests/test_render_fixtures.py``.
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, date, datetime, time, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "crates" / "narthex-core" / "tests" / "fixtures"))
sys.path.insert(0, str(ROOT / "packages" / "narthex" / "src"))

from narthex.core.codecs import codec  # noqa: E402
from narthex.core.errors import OutputError  # noqa: E402
from narthex.output.plain import PlainOutput  # noqa: E402
from narthex.output.tsv import records as tsv_records  # noqa: E402
from narthex.runtime.invocation import json_line  # noqa: E402

# ------------------------------------------------------------------ values


def tagged(value: Any) -> Any:
    """A value as the fixtures carry it: JSON, with tags for the typed leaves."""
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        if value != value:
            return {"$float": "nan"}
        if value == float("inf"):
            return {"$float": "inf"}
        if value == float("-inf"):
            return {"$float": "-inf"}
        return value
    if isinstance(value, Decimal):
        return {"$decimal": str(value)}
    if isinstance(value, (datetime, date, time)):
        return {"$moment": value.isoformat()}
    if isinstance(value, Duration):
        return {"$duration": value.nanoseconds}
    if isinstance(value, (bytes, bytearray)):
        return {"$bytes": list(value)}
    if isinstance(value, dict):
        return {name: tagged(item) for name, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [tagged(item) for item in value]
    raise TypeError(f"no fixture encoding for {type(value).__name__}")


class Duration:
    """A duration in nanoseconds: Go's own representation, the input the formatter takes."""

    def __init__(self, nanoseconds: int) -> None:
        self.nanoseconds = nanoseconds


def go_duration(nanoseconds: int) -> str:
    """A duration in nanoseconds as Go writes it: exact ``Duration.String`` (golang/go src/time)."""
    negative = nanoseconds < 0
    u = -nanoseconds if negative else nanoseconds
    out: str
    if u < 1_000_000_000:
        # Smaller units: ns, µs or ms, with the fraction's trailing zeros gone.
        if u == 0:
            out = "0s"
        elif u < 1_000:
            out = f"{u}ns"
        elif u < 1_000_000:
            out = _frac(u, 3) + _int(u // 1_000) + "µs"
        else:
            out = _frac(u, 6) + _int(u // 1_000_000) + "ms"
    else:
        seconds, rest = divmod(u, 1_000_000_000)
        out = _frac(rest, 9) + _int(seconds % 60) + "s"
        minutes = seconds // 60
        if minutes > 0:
            out = _int(minutes % 60) + "m" + out
            hours = minutes // 60
            if hours > 0:
                out = _int(hours) + "h" + out
    return f"-{out}" if negative else out


def _frac(v: int, prec: int) -> str:
    """Go's ``fmtFrac``: the fraction of ``v / 10**prec``, trailing zeros and point dropped."""
    digits: list[str] = []
    printing = False
    for _ in range(prec):
        digit = v % 10
        printing = printing or digit != 0
        if printing:
            digits.append(str(digit))
        v //= 10
    if not digits:
        return ""
    return "." + "".join(reversed(digits))


def _int(v: int) -> str:
    return str(v)


# ------------------------------------------------------------------ formats


def width(text: str) -> int:
    """The display width of one line: Rich's cell table, summed (decision-10)."""
    from rich.cells import get_character_cell_size

    return sum(get_character_cell_size(character) for character in text)


def _json_error(value: Any) -> dict[str, str] | None:
    """What ``json_line`` refuses: the message and hint of the OutputError, when it raises."""
    try:
        json_line(value)
    except OutputError as error:
        body = {"message": str(error)}
        if error.hint is not None:
            body["hint"] = error.hint
        return body
    return None


# ------------------------------------------------------------------ batteries

FLOATS: list[float] = [
    0.0, -0.0, 1.0, -1.0, 0.1, 0.0001, 1e-5, 0.000012345,
    100.0, 1234567890.0, 1e15, 1e16, 1e17, 1.5e16, 123456789.123456,
    2.5, -2.5e-10, 3.141592653589793, 1.7976931348623157e308, 5e-324,
    2.2250738585072014e-308, 9007199254740992.0, 0.5, -0.000001, 1e100,
    6.02e23, 1e-7, 123.456, 1e6, 1e20, 0.30000000000000004, 1.1, 1e-4,
    4.9e-324, 123456789012345678901234567890.0, -1e16, 2.0, 0.00009999999,
]

MOMENTS: list[Any] = [
    datetime(2026, 12, 21, 14, 30, 45),
    datetime(2026, 3, 4, 5, 6, 7, 123456),
    datetime(2026, 12, 21, tzinfo=UTC),
    datetime(2026, 1, 2, 3, 4, 5, 123456, tzinfo=UTC),
    datetime(2026, 12, 21, 14, 30, 45, tzinfo=timezone(timedelta(hours=2))),
    datetime(2026, 12, 21, 14, 30, 45, tzinfo=timezone(timedelta(hours=-5, minutes=30))),
    date(2026, 12, 21),
    date(1, 1, 1),
    time(14, 30, 45),
    time(9, 30, 0, 500000),
    time(12, 0, 0, tzinfo=UTC),
]

DURATIONS: list[int] = [
    0, 1, 15, 999, 1_000, 1_500, 999_999, 1_000_000, 1_500_000,
    500_000_000, 999_999_999, 1_000_000_000, 1_000_000_000_500,
    1_500_000_000, 10_000_000_000, 59_000_000_000, 60_000_000_000,
    61_000_000_000, 90_000_000_000, 3_599_000_000_000, 3_600_000_000_000,
    3_600_250_000_000, 3_661_000_000_000, 5_400_000_000_000,
    86_400_000_000_000, 90_061_000_000_000, -90_000_000_000,
    -1_500_000_000, -1, 100_000_000_000_000_000,
]

WIDTHS: list[str] = [
    "", "a", "hello world", "界", "日本語", "Ω", "±", "é",
    "é", "😀", "👨‍👩‍👧", "한글", "─────", "mixed界abc", "µ", " ",
    "→", "★", "０", "́x", "é́", "ę́", "☕", "⚠️",
    "🇬🇧", "ᄀᄀ", "ｱ", "①", "█", "│└",
]

ROWS: list[dict[str, Any]] = [
    {"id": 1, "name": "alpha", "state": "open"},
    {"id": 2, "name": "be,ta", "state": ""},
    {"id": 3, "name": "gam\tma", "state": "closed"},
]

RENDER_VALUES: list[tuple[str, Any]] = [
    ("null", None),
    ("true", True),
    ("false", False),
    ("int", 42),
    ("negative-int", -7),
    ("zero", 0),
    ("str", "text"),
    ("empty-str", ""),
    ("tab-str", "with\ttab"),
    ("newline-str", "line\nbreak"),
    ("control-str", "\x1f\x7f"),
    ("unicode-str", "界 unicode"),
    ("float", 1.5),
    ("float-scientific", 1e16),
    ("float-small", 0.00001),
    ("float-nan", float("nan")),
    ("float-inf", float("inf")),
    ("decimal", Decimal("1.50")),
    ("decimal-negative", Decimal("-0.001")),
    ("moment-naive", datetime(2026, 12, 21, 14, 30, 45)),
    ("moment-utc", datetime(2026, 12, 21, tzinfo=UTC)),
    ("moment-offset", datetime(2026, 12, 21, 14, 30, 45, tzinfo=timezone(timedelta(hours=2)))),
    ("moment-date", date(2026, 12, 21)),
    ("bytes", b"hi"),
    ("bytes-utf8", "héllo".encode()),
    ("bytes-invalid", bytes([0xFF, 0x41])),
    # Malformed tags (task-87): a single-key object whose `$`-key collides
    # with a framework tag but whose value is not a valid tag value. The
    # reference never tags a `$`-key of its own, so it renders each as the
    # record it is; Rust must refuse the malformed tag the same way rather
    # than panic or truncate.
    ("bytes-not-array", {"$bytes": "not-an-array"}),
    ("bytes-non-integer-element", {"$bytes": [1.5]}),
    ("bytes-out-of-range", {"$bytes": [300]}),
    ("float-unknown-name", {"$float": "seven"}),
    ("empty-list", []),
    ("list-scalars", [1, "a", None, True]),
    ("list-lists", [[1, 2], [3, 4]]),
    ("list-mixed", [1, "a"]),
    ("empty-record", {}),
    ("record-fields", {"id": 1, "amount": 10, "total": 12}),
    ("record-nested", {"name": "a", "tags": ["x", "y"], "meta": {"k": 1}}),
    ("record-uniform-keys", {"a": 1, "b": {"c": 2}}),
    ("rows", ROWS),
    ("rows-scalar-first", [{"id": 1}, "plain"]),
    ("records-different-keys", [{"a": 1}, {"b": 2}]),
    ("list-of-records-with-list", [{"id": 1, "tags": ["x"]}, {"id": 2, "tags": ["y"]}]),
    ("list-with-record-and-scalar", [{"a": 1}, "s"]),
    ("list-empty-strings", ["", "x"]),
    ("single-record", {"name": "value", "count": 2}),
]


# ------------------------------------------------------------------ cases


def format_cases() -> dict[str, Any]:
    cases: list[dict[str, Any]] = []
    for value in FLOATS:
        cases.append({"kind": "float_text", "input": tagged(value), "expected": str(value)})
        error = _json_error(value)
        if error is not None:
            cases.append({"kind": "float_json", "input": tagged(value), "error": error})
        else:
            cases.append({"kind": "float_json", "input": tagged(value), "expected": json_line(value)})
    for nonfinite in float("nan"), float("inf"), float("-inf"):
        cases.append({"kind": "float_text", "input": tagged(nonfinite), "expected": str(nonfinite)})
        cases.append({"kind": "float_json", "input": tagged(nonfinite), "error": _json_error(nonfinite)})
    for value in MOMENTS:
        cases.append({"kind": "moment_text", "input": tagged(value), "expected": codec.text_of(value)})
        cases.append({
            "kind": "moment_json",
            "input": tagged(value),
            "expected": json.dumps(codec.json_of(value), ensure_ascii=False, separators=(",", ":")),
        })
    for nanoseconds in DURATIONS:
        cases.append({"kind": "duration_text", "input": tagged(Duration(nanoseconds)), "expected": go_duration(nanoseconds)})
        cases.append({
            "kind": "duration_json",
            "input": tagged(Duration(nanoseconds)),
            "expected": json.dumps(go_duration(nanoseconds), ensure_ascii=False, separators=(",", ":")),
        })
    for text in WIDTHS:
        cases.append({"kind": "width", "input": text, "expected": width(text)})
    return {"cases": cases}


def render_cases() -> dict[str, Any]:
    cases: list[dict[str, Any]] = []
    for name, value in RENDER_VALUES:
        payload = tagged(value)
        error = _json_error(value)
        case: dict[str, Any] = {"label": name, "value": payload}
        if error is not None:
            case["json_error"] = error
        else:
            case["json"] = json_line(value)
        written = tsv_records(value)
        case["tsv"] = written
        case["view"] = PlainOutput(Screen()).view(value)
        cases.append(case)
    # The table, with the shapes a table is asked for: columns, rows, a title, a caption.
    cases.append({
        "label": "table-rows",
        "kind": "table",
        "columns": ["id", "name", "state"],
        "rows": [[row["id"], row["name"], row["state"]] for row in ROWS],
        "expected": PlainOutput(Screen()).table(
            ["id", "name", "state"],
            [[row["id"], row["name"], row["state"]] for row in ROWS],
        ),
    })
    cases.append({
        "label": "table-title-caption",
        "kind": "table",
        "columns": ["a", "longer column"],
        "rows": [[1, "x"], [22, "yy"]],
        "title": "A title",
        "caption": "A caption",
        "expected": PlainOutput(Screen()).table(
            ["a", "longer column"], [[1, "x"], [22, "yy"]], title="A title", caption="A caption"
        ),
    })
    cases.append({
        "label": "table-uneven-row",
        "kind": "table",
        "columns": ["a", "b"],
        "rows": [[1], [2, "x"]],
        "expected": PlainOutput(Screen()).table(["a", "b"], [[1], [2, "x"]]),
    })
    for name, value in [
        ("tree-record", {"name": "a", "nested": {"k": 1}, "items": ["x", "y"], "scalar": 2}),
        ("tree-list", [{"id": 1}, {"id": 2}]),
        ("tree-scalar", "text"),
        ("tree-empty", {}),
    ]:
        cases.append({"label": name, "kind": "tree", "value": tagged(value), "expected": PlainOutput(Screen()).tree(value)})
    out = PlainOutput(Screen())
    cases += [
        {"label": "rule", "kind": "rule", "title": "", "width": 40, "expected": out.rule()},
        {"label": "rule-title", "kind": "rule", "title": "Title", "width": 40, "expected": out.rule("Title")},
        {"label": "panel", "kind": "panel", "text": "one\ntwo line", "title": "Box", "expected": out.panel("one\ntwo line", title="Box")},
        {"label": "panel-notitle", "kind": "panel", "text": "body", "title": None, "expected": out.panel("body")},
        {"label": "columns", "kind": "columns", "items": ["aa", "bbbb", "c"], "width": 40, "expected": out.columns(["aa", "bbbb", "c"])},
        {"label": "columns-empty", "kind": "columns", "items": [], "width": 40, "expected": out.columns([])},
        {"label": "padding", "kind": "padding", "text": "x\ny", "size": 1, "expected": out.padding("x\ny")},
        {"label": "padding-2", "kind": "padding", "text": "x", "size": 2, "expected": out.padding("x", size=2)},
        {"label": "align-left", "kind": "align", "text": "ab\ncd", "where": "left", "width": 6, "expected": out.align("ab\ncd", width=6)},
        {"label": "align-right", "kind": "align", "text": "ab\ncd", "where": "right",
         "width": 6, "expected": out.align("ab\ncd", where="right", width=6)},
        {"label": "align-center", "kind": "align", "text": "ab\ncd", "where": "center",
         "width": 6, "expected": out.align("ab\ncd", where="center", width=6)},
        {"label": "syntax", "kind": "syntax", "code": "one\ntwo", "line_numbers": True, "expected": out.syntax("one\ntwo", line_numbers=True)},
        {"label": "syntax-plain", "kind": "syntax", "code": "one\ntwo", "line_numbers": False, "expected": out.syntax("one\ntwo")},
        {"label": "markdown", "kind": "markdown", "text": "# Title\n", "expected": out.markdown("# Title\n")},
        {"label": "style", "kind": "style", "text": "plain", "expected": out.style("plain", color="red", bold=True)},
        {"label": "help-newline", "kind": "help", "text": "usage: x\n", "expected": out.help("usage: x\n")},
        {"label": "help-adds-newline", "kind": "help", "text": "usage: x", "expected": out.help("usage: x")},
    ]
    return {"cases": cases}


class Screen:
    """A terminal of a fixed width with no colour: what PlainOutput lays text out for."""

    width = 40
    color = False
    unicode = False
    tty = True


def _dump(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def all() -> dict[str, str]:
    return {"cases": _dump(render_cases())}


def format_all() -> dict[str, str]:
    return {"cases": _dump(format_cases())}


def write_all() -> None:
    for kind, produced in (("render", all()), ("format", format_all())):
        target = ROOT / "crates" / "narthex-core" / "tests" / "fixtures" / kind
        target.mkdir(parents=True, exist_ok=True)
        for name, text in produced.items():
            (target / f"{name}.json").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    write_all()
