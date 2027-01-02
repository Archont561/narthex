"""The bytes `<app> shell` answers with, rendered by the reference (task-94).

A completion script is compared by a shell, not by a reader, so the two faces
have to agree byte for byte. The Python service is the reference: it renders
`packages/narthex/src/narthex/shell/templates/*.j2` and decides where each
shell loads its script from. The Rust host renders the same templates from
`crates/narthex/src/shell/`, and `crates/narthex/tests/shell_scripts.rs` holds
it to this file.

The file is generated, never written by hand: this module is its only writer,
`python -m narthex_repo.shell_fixtures --write` regenerates it, and
`tools/tests/test_shell_fixtures.py` fails when the committed copy and the
templates it claims to be disagree. Two applications are recorded rather than
one, because the templates put the app's name in two shapes -- as it is typed
and as a function name -- and a name without a dash would let a wrong
substitution pass.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

#: The applications the file records: one whose function name differs from the
#: command it is typed as, and one that is a single word.
APPS = ("invoice-demo", "narthex")

#: The home directory and the environment the paths are built from. Frozen, so
#: a difference in the file is a difference in behaviour rather than a
#: difference in who ran the generator.
HOME = "/home/ada"
ENVIRONMENT = {"HOME": HOME, "PATH": "/usr/bin"}

#: Where the file lives, relative to the repository root.
PATH = Path("conformance") / "shell" / "scripts.json"

SCRIPT = """\
Both faces answer `<app> shell`: the completion scripts, the directory of them
with its README, and the places each shell loads a script from. A script is
read by a shell and compared by nobody, so this file is the comparison: the
Python service renders it, and the Rust host is held to it byte for byte.

Regenerate with `python -m narthex_repo.shell_fixtures --write`. An entry that
stops matching the templates fails `tools/tests/test_shell_fixtures.py`; a
Rust host that renders something else fails
`crates/narthex/tests/shell_scripts.rs`."""


def fixtures() -> dict[str, Any]:
    """The whole shell surface of every recorded application, as the reference renders it."""
    # Imported here, not at module import: a tool that only reads the file has
    # no reason to put the Python package on its path.
    from narthex.shell.complete import readme
    from narthex.shell.kinds import ShellKind

    home = Path(HOME)
    apps: dict[str, Any] = {}
    for app in APPS:
        shells = []
        for kind in ShellKind:
            target = kind.default_path(app, env=ENVIRONMENT, home=home)
            shells.append(
                {
                    "name": kind.value,
                    "filename": kind.filename(app),
                    "path": str(target),
                    "next_steps": kind.next_steps(target),
                }
            )
        apps[app] = {
            "scripts": {kind.value: kind.script(app) for kind in ShellKind},
            "readme": readme(app, env=ENVIRONMENT, home=home),
            "shells": shells,
        }
    return {
        "schema_version": 1,
        "what": SCRIPT,
        "environment": ENVIRONMENT,
        "home": HOME,
        "apps": apps,
    }


def render() -> str:
    """The file as it is committed: sorted keys, two-space indent, one trailing newline."""
    return json.dumps(fixtures(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    """Write the file, or check it: `--write` regenerates, nothing else checks."""
    import sys

    arguments = sys.argv[1:] if argv is None else argv
    target = Path(__file__).resolve().parents[3] / PATH
    text = render()
    if "--write" in arguments:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        print(f"wrote {PATH}")
        return 0
    if target.read_text(encoding="utf-8") != text:
        print(f"{PATH} does not match the templates; run `--write`")
        return 1
    print(f"{PATH} matches the templates")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
