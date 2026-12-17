"""The tools scenarios and their goldens stay together, with machine facts tagged out."""

from __future__ import annotations

import re
from pathlib import Path

FEATURES = Path(__file__).resolve().parents[1] / "features"
GOLDEN_ROOT = Path(__file__).resolve().parents[1] / "tests" / "golden" / "scenarios"

CHANNEL = re.compile(r"the (?:output|error) (?:is|says|holds)\b|the (?:record|exit code) is\b")
QUOTED = re.compile(r"([\"'])(.*?)\1")
NEGATIVE = re.compile(r"does not hold|does not say|never holds|is not in")


def _feature_is_environment(path: Path) -> bool:
    """True when the feature itself is tagged with machine-dependent expectations."""
    tagged = False
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("Feature:"):
            return tagged
        if stripped.startswith("@") and "@environment" in stripped:
            tagged = True
    return False


def _slug(title: str) -> str:
    """The pytest-bdd test name used in the golden filename."""
    for mark in ("'", "-", "\u2019"):
        title = re.sub(rf"(?<=\w){mark}(?=\w)", "", title.lower())
    return "test_" + re.sub(r"[^a-z0-9]+", "_", title).strip("_")


def _scenarios(path: Path) -> list[tuple[str, str]]:
    """Feature scenario titles and bodies, excluding feature-level environment tags."""
    if _feature_is_environment(path):
        return []
    text = path.read_text(encoding="utf-8")
    matches = list(re.finditer(r"(?m)^  (?:Scenario|Scenario Outline): (.+)$", text))
    return [
        (match.group(1), text[match.end() : matches[index + 1].start() if index + 1 < len(matches) else len(text)])
        for index, match in enumerate(matches)
    ]


def _claims(path: Path) -> list[str]:
    """Short quoted answers that feature steps assert about a command run."""
    if _feature_is_environment(path):
        return []
    found: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        step = line.strip()
        if not step.startswith(("Then ", "And ", "But ")) or not CHANNEL.search(step) or NEGATIVE.search(step):
            continue
        match = QUOTED.search(step)
        if match and match.group(2) and len(match.group(2)) <= 40:
            found.append(match.group(2))
    return found


def _flat(text: str) -> str:
    """Collapse whitespace as the scenario's substring assertions do."""
    return " ".join(text.split())


def test_tools_golden_inventory_matches_the_split() -> None:
    """The forty-four run goldens belong to tools features; runtime assets live elsewhere."""
    goldens = list(GOLDEN_ROOT.rglob("*.txt"))
    assert len(goldens) == 44, "recount the tools golden inventory when a scenario changes"

    missing: list[str] = []
    run_scenarios = 0
    for feature in sorted(FEATURES.rglob("*.feature")):
        module = {"deps": "routes", "docs": "inspect", "explain": "inspect"}.get(feature.stem, feature.stem)
        for title, body in _scenarios(feature):
            if not any(word in body for word in ("the output", "the error", "the exit code", "the record")):
                continue
            run_scenarios += 1
            golden = GOLDEN_ROOT / "tests" / "cli" / f"test_{module}" / f"{_slug(title)}.txt"
            if not golden.is_file():
                missing.append(f"{feature.relative_to(FEATURES)}: {title}")

    assert run_scenarios == 44
    assert not missing, "tool scenarios with command results lack goldens:\n" + "\n".join(missing)


def test_tool_feature_claims_are_present_in_their_golden_set() -> None:
    """A feature cannot claim a short answer that none of the package's golden runs contain."""
    goldens = [path.read_text(encoding="utf-8") for path in GOLDEN_ROOT.rglob("*.txt")]
    claims = [claim for feature in FEATURES.rglob("*.feature") for claim in _claims(feature)]
    assert len(claims) == 38, "the tools features make 38 short, quoted result claims"
    missing = [claim for claim in claims if not any(_flat(claim) in _flat(golden) for golden in goldens)]
    assert not missing, missing


def test_doctor_answers_are_tagged_as_environment_dependent() -> None:
    """The five doctor results vary by machine, so the feature tag must keep them out of goldens."""
    doctor = FEATURES / "cli" / "doctor.feature"
    text = doctor.read_text(encoding="utf-8")
    assert _feature_is_environment(doctor)
    assert len(_claims(doctor)) == 0
    untagged = text.replace("@environment\n", "")
    claims = sum(
        bool(CHANNEL.search(line.strip()) and QUOTED.search(line.strip()) and not NEGATIVE.search(line.strip()))
        for line in untagged.splitlines()
        if line.strip().startswith(("Then ", "And ", "But "))
    )
    assert claims == 5
    assert not list(GOLDEN_ROOT.rglob("*doctor*.txt"))
