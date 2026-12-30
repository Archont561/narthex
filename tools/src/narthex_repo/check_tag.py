"""Refuse a release whose tag and every version source agree on one release."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from narthex_repo._lib import release as release_metadata  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
_STABLE_TAG = re.compile(r"v(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\Z")


def main() -> None:
    """Validate the tag, Python distributions, Python/Cargo workspaces, and dependency range."""
    tag = os.environ.get("NARTHEX_RELEASE_TAG")
    if not tag:
        raise SystemExit("NARTHEX_RELEASE_TAG must be set to the release tag")

    try:
        versions = release_metadata.read_release_versions(ROOT)
    except release_metadata.ReleaseMetadataError as exc:
        raise SystemExit(str(exc)) from exc

    if not _STABLE_TAG.fullmatch(tag):
        raise SystemExit(f"release tag must use vMAJOR.MINOR.PATCH; found {tag!r}")

    expected = f"v{versions['narthex']}"
    if tag != expected:
        raise SystemExit(f"tag {tag!r} does not name the version: expected {expected!r}")


if __name__ == "__main__":
    main()
