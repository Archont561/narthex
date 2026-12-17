"""Generate the public Python API pages for the Fumadocs site with Fumero."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from fumero import Config, generate

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"

# Fumero reads Python source through Griffe. Keep the working package, not an
# installed copy, at the front of its search path so the docs match this tree.
sys.path.insert(0, str(ROOT / "packages" / "narthex" / "src"))

base_path = os.environ.get("NEXT_BASE_PATH", "").strip().rstrip("/")
if base_path and not base_path.startswith("/"):
    base_path = f"/{base_path}"

result = generate(
    "narthex",
    Config(
        output=DOCS / "src" / "content" / "docs" / "reference" / "python-api",
        base_url=f"{base_path}/docs/reference/python-api",
        clean=True,
        with_meta=True,
    ),
)

for unresolved in result.unresolved:
    print(f"unresolved Fumero API link: {unresolved}", file=sys.stderr)

if not result.ok:
    raise SystemExit(1)

print(f"Generated {len(result.pages)} public API pages from narthex.__all__.")
