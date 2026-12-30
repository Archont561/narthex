"""Render the repository's Markdown from `templates/`, or check that it is current.

`templates/` in this repository holds documents generated *for the repository*:
the root README, the package README, the agent and contributor instructions, and
the security and conduct policies. They ship nowhere. The runtime's own templates live inside `packages/narthex/src/narthex/**/templates/`.
CLI templates live in `packages/narthex-tools/src/narthex_tools/adapters/templates/`.
This module only renders the repository-level Markdown policies and guide.

    pixi run --locked -e lint crossgrain run docs-generate # rewrite the files
    pixi run --locked -e lint crossgrain run docs-check    # fail if a file is stale
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

ROOT = Path(__file__).resolve().parents[3]

#: template under `templates/` -> the file it renders
OUTPUTS = {
    "readme.md.j2": "README.md",
    "agents.md.j2": "AGENTS.md",
    "contributing.md.j2": "CONTRIBUTING.md",
    "security.md.j2": "SECURITY.md",
    "code-of-conduct.md.j2": "CODE_OF_CONDUCT.md",
}


def render_all() -> dict[Path, str]:
    """Every rendered document, by the path it belongs at."""
    environment = Environment(
        loader=FileSystemLoader(str(ROOT / "templates")),
        undefined=StrictUndefined,
        autoescape=select_autoescape(
            enabled_extensions=("html", "htm", "xml", "html.j2", "htm.j2", "xml.j2"),
            default_for_string=False,
            default=False,
        ),
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )
    return {ROOT / target: environment.get_template(name).render() for name, target in OUTPUTS.items()}


def main(argv: list[str] | None = None) -> int:
    """Write the documents, or with ``--check`` report the ones that are stale."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="report stale files instead of writing them")
    args = parser.parse_args(argv)
    stale: list[Path] = []
    for path, text in render_all().items():
        if args.check:
            if not path.is_file() or path.read_text(encoding="utf-8") != text:
                stale.append(path)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    for path in stale:
        print(f"stale: {path.relative_to(ROOT)}", file=sys.stderr)
    return 1 if stale else 0


if __name__ == "__main__":
    raise SystemExit(main())
