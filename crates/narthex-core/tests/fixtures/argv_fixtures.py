"""The tokenize and bind stage fixtures (task-31), written by the Python reference.

Three files under ``argv/``, all produced by narthex's own code:

* ``grammar.json`` -- the manifest of the ``grammar`` app, whose one command
  carries every input shape the grammar bends around: a typed positional, a
  repeatable option, a required switch, an enum, and options bound to
  environment variables. It round-trips through the Rust reader like every
  document under ``documents/``.
* ``cases.json`` -- command lines (``app``, ``argv``, ``env``) beside the
  outcome the Rust binder must produce: ``run`` with the values, the provenance
  of every parameter and the root flags; ``help``; ``version``; ``prompt`` for
  a required parameter nothing supplies; or ``refuse`` with the exact message.
  The expectations come from the reference implementation itself --
  ``version_flag``, ``resolve`` and ``parse``, plus the argv/env/default
  precedence of doc-18 §6 -- so the Rust side is judged against Python's
  answers, not against a re-reading of the spec.
* ``tokens.json`` -- the tokenizer's own contract: for a raw token, whether it
  is an option word (the ``-.?\\d`` rule of doc-18 §4), its ``--name``/``value``
  split at the first ``=``, and whether it is the ``--`` that ends the option
  region.

Settings validation and prompting are later stages: a line whose ``--set``
names no setting binds here and is refused by the settings stage, and a
parameter this module reports as ``prompt`` is one the engine asks its host
about. The stage runner is ``crates/narthex-core/tests/argv.rs``; the
freshness test is ``tools/tests/test_argv_fixtures.py``.

Regenerate from the repository root with::

    python -c "import sys; sys.path.insert(0, 'crates/narthex-core/tests/fixtures'); import argv_fixtures; argv_fixtures.write_all()"
"""

from __future__ import annotations

import enum
import sys
from pathlib import Path
from typing import Any, Literal

# The package under test, and the fixture module this one reads beside it --
# both reached from the file itself, so the module imports the same way from
# a script, from ``python -c`` and from the freshness test's loader.
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "packages" / "narthex" / "src"))

import ir_documents  # noqa: E402

from narthex import App, Argument, Option  # noqa: E402
from narthex.core.conversion import convert  # noqa: E402
from narthex.core.errors import UsageError  # noqa: E402
from narthex.runtime.argv.parsing import parse, resolve  # noqa: E402
from narthex.runtime.argv.selection import is_option  # noqa: E402
from narthex.runtime.engine import version_flag  # noqa: E402

#: The repository root: ``file`` in the grammar document is relative to it.
ROOT = Path(__file__).resolve().parents[4]


def grammar() -> App[Any]:
    """The app the grammar-only shapes live in: one command, six inputs."""
    app: App[Any] = App("grammar", help="Grammar app.")

    @app.cmd
    def pick(
        n: int = Argument(),
        *,
        tag: list[str] = Option([]),
        force: bool = Option(),
        level: Literal["low", "high"] = Option("low"),
        when: str = Option("now", env="GRAMMAR_WHEN"),
        step: int = Option(1, env="GRAMMAR_STEP"),
    ) -> dict[str, Any]:
        """Pick a number."""
        return {"n": n, "tag": tag, "force": force, "level": level.value, "when": when, "step": step}

    return app


def jsonable(value: Any) -> Any:
    """A converted value as the IR and the fixtures hold it: an enum is its value."""
    if isinstance(value, enum.Enum):
        return jsonable(value.value)
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if isinstance(value, dict):
        return {key: jsonable(item) for key, item in value.items()}
    raise TypeError(f"the fixtures cannot hold {type(value).__name__}")


def options_of(options: Any) -> dict[str, Any]:
    """The root flags as the fixture records them: every field, and the overrides."""
    return {
        "json": options.json,
        "dry_run": options.dry_run,
        "no_input": options.no_input,
        "yes": options.yes,
        "debug": options.debug,
        "no_color": options.no_color,
        "table": options.table,
        "overrides": dict(options.overrides),
    }


def outcome(app: App[Any], argv: list[str], env: dict[str, str]) -> dict[str, Any]:
    """What the stage must answer for one line: Python's own resolve and parse, then provenance.

    Precedence is doc-18 §6: the command line, then a non-empty environment
    variable, then the declared default -- the same three layers ``engine``
    applies, read here without a host so that a parameter with nothing behind
    it is reported as a prompt instead of being asked for.
    """
    if version_flag(argv):
        return {"outcome": "version"}
    try:
        resolved = resolve(app.tree(), argv)
    except UsageError as exc:
        return {"outcome": "refuse", "message": str(exc)}
    if resolved.help:
        return {"outcome": "help", "path": list(resolved.node.path)}
    command = resolved.node.command
    if command is None:
        # A group that names no command of its own answers with its help
        # (doc-18 §7): the empty line and ``inner`` both land here.
        return {"outcome": "help", "path": list(resolved.node.path)}
    try:
        parsed = parse(command, resolved.tokens)
    except UsageError as exc:
        return {"outcome": "refuse", "message": str(exc)}
    values: dict[str, Any] = {}
    origins: dict[str, str] = {}
    for param in command.inputs:
        if param.name in parsed.values:
            values[param.name] = jsonable(parsed.values[param.name])
            origins[param.name] = "argv"
        elif param.env is not None and env.get(param.env):
            try:
                value = convert(param.type, env[param.env], what=param.env, converter=param.convert)
            except UsageError as exc:
                return {"outcome": "refuse", "message": str(exc)}
            values[param.name] = jsonable(value)
            origins[param.name] = "env"
        elif param.required:
            return {"outcome": "prompt", "name": param.name}
        else:
            values[param.name] = jsonable(param.default)
            origins[param.name] = "default"
    return {
        "outcome": "run",
        "path": list(resolved.node.path),
        "values": values,
        "origins": origins,
        "options": options_of(parsed.options),
    }


def case(app: App[Any], argv: list[str], env: dict[str, str] | None = None) -> dict[str, Any]:
    """One fixture case: the line, the environment it runs under, and the expected outcome."""
    entry: dict[str, Any] = {"app": app.name, "argv": list(argv)}
    if env:
        entry["env"] = dict(env)
    entry["expect"] = outcome(app, list(argv), {} if env is None else dict(env))
    return entry


def _bind_cases() -> list[dict[str, Any]]:
    """Every bind case, demo first: the reference document, then the grammar shapes."""
    demo = ir_documents.demo()
    g = grammar()
    cases = [
        # -- a line that runs, and where each value came from
        case(demo, ["greet", "jan"]),
        case(demo, ["greet", "jan", "--times", "3"]),
        case(demo, ["greet", "jan", "--times=3"]),
        case(demo, ["greet", "jan", "--loud"]),
        case(demo, ["greet", "jan", "--no-loud"]),
        case(demo, ["greet", "jan", "--loud=false"]),
        case(demo, ["greet", "jan", "--loud=true"]),
        case(demo, ["greet", "jan", "--mode", "b"]),
        case(demo, ["greet", "jan", "--step", "-5"]),
        case(demo, ["greet", "-5"]),
        case(demo, ["greet", "jan", "--endpoint=https://argv.test"], {"DEMO_URL": "https://env.test"}),
        case(demo, ["greet", "jan"], {"DEMO_URL": "https://env.test"}),
        case(demo, ["greet", "jan"], {"DEMO_URL": ""}),
        # -- root flags, wherever they stand
        case(demo, ["--json", "greet", "jan"]),
        case(demo, ["greet", "--json", "jan"]),
        case(demo, ["greet", "jan", "--json"]),
        case(demo, ["-y", "greet", "jan"]),
        case(demo, ["--set", "a=1", "greet", "jan"]),
        case(demo, ["--set=a=1", "greet", "jan"]),
        # -- help and version
        case(demo, ["--version"]),
        case(demo, ["greet", "--version"]),
        case(demo, ["--bogus", "--version"]),
        case(demo, ["greet", "jan", "--", "--version"]),
        case(demo, ["--help"]),
        case(demo, ["-h"]),
        case(demo, ["greet", "--help"]),
        case(demo, ["greet", "--help", "--bogus"]),
        case(demo, ["greet", "--bogus", "--help"]),
        case(demo, ["--bogus", "--help"]),
        case(demo, ["clac", "--help"]),
        case(demo, []),
        case(demo, ["inner"]),
        # -- refusals: unknown words and options, with their suggestions
        case(demo, ["clac"]),
        case(demo, ["greett", "x"]),
        case(demo, ["inner", "bogus"]),
        case(demo, ["--jsno", "greet", "jan"]),
        case(demo, ["--timse", "3"]),
        case(demo, ["--dryrun", "greet", "jan"]),
        case(demo, ["greet", "jan", "--bogus"]),
        case(demo, ["greet", "jan", "--time", "2"]),
        case(demo, ["greet", "jan", "--dryrun"]),
        case(demo, ["greet", "jan", "--no-endpoint"]),
        case(demo, ["greet", "jan", "-x"]),
        case(demo, ["greet", "-x"]),
        case(demo, ["util", "shell", "-a"]),
        # -- refusals: arity, values and the option region
        case(demo, ["greet", "--times"]),
        case(demo, ["greet", "jan", "--times", "--json"]),
        case(demo, ["greet", "jan", "--times", "-5"]),
        case(demo, ["greet", "jan", "--set"]),
        case(demo, ["--set", "novalue", "greet", "jan"]),
        case(demo, ["greet", "jan", "extra"]),
        case(demo, ["greet", "jan", "--", "--help"]),
        case(demo, ["greet", "jan", "--times", "abc"]),
        case(demo, ["greet", "jan", "--step", "x"]),
        case(demo, ["greet", "jan", "--loud", "maybe"]),
        case(demo, ["greet", "jan", "--loud="]),
        case(demo, ["greet", "jan", "--mode", "c"]),
        case(demo, ["util", "chek"]),
        # -- a parameter nothing supplies is a prompt, not a refusal
        case(demo, ["greet"]),
        # -- the variadic: the rest of the line, root flags included
        case(demo, ["util", "shell", "ps", "-a"]),
        case(demo, ["util", "shell", "ps", "--json"]),
        case(demo, ["util", "shell", "--", "-c"]),
        case(demo, ["util"]),
        # -- a builtin command binds here; the settings stage judges its key later
        case(demo, ["config", "get", "x"]),
        case(demo, ["shell", "install", "--shell", "bash"]),
        # -- the grammar app: typed positionals, repetition, a required switch
        case(g, ["pick", "3"]),
        case(g, ["pick"]),
        case(g, ["pick", "abc"]),
        case(g, ["pick", "3", "--force"]),
        case(g, ["pick", "3", "--force", "--tag", "a", "--tag", "b"]),
        case(g, ["pick", "3", "--force", "--level", "high"]),
        case(g, ["pick", "3", "--force", "--level", "mid"]),
        case(g, ["pick", "3", "--force", "--level", "log"]),
        case(g, ["pick", "3", "--force", "--when", "tomorrow"]),
        case(g, ["pick", "3", "--force"], {"GRAMMAR_WHEN": "today"}),
        case(g, ["pick", "3", "--force"], {"GRAMMAR_WHEN": ""}),
        case(g, ["pick", "3", "--force"], {"GRAMMAR_STEP": "abc"}),
        case(g, ["pick", "3", "--force"], {"GRAMMAR_STEP": "7"}),
        case(g, ["pick", "3", "--force", "--no-force"]),
        case(g, ["pick", "3", "--force=false"]),
        case(g, ["pick", "3", "--force", "4"]),
        case(g, ["pick", "3", "--force", "--tag"]),
        case(g, ["pick", "3", "--force", "--tagg", "x"]),
        case(g, ["pickk", "3"]),
        case(g, ["pick", "--help"]),
        # -- argparse's own edge rules: what may fill a value or a positional
        #    slot is the negative-number test (-\d+ or -\d*\.\d+), not the
        #    framework's is_option -- and a lone "-" is neither.
        case(demo, ["greet", "-"]),
        case(demo, ["greet", "-.5"]),
        case(demo, ["greet", "--", "jan"]),
        case(demo, ["greet", "jan", "--"]),
        case(demo, ["greet", "-3.0e9"]),
        case(demo, ["greet", "jan", "--times", "-3.0e9"]),
        case(demo, ["greet", "jan", "--times", "-"]),
        # -- a needs-value beats an unknown option, whichever stands first
        case(demo, ["greet", "jan", "--bogus", "--times"]),
        case(demo, ["greet", "jan", "--times", "--bogus"]),
        # -- an unknown option is refused before the word that follows it is a
        #    positional; a value written on a root switch is its needs-value on
        #    the long spelling and argparse's own wording on the short one
        case(demo, ["greet", "--bogus", "2"]),
        case(demo, ["greet", "--json=true"]),
        case(demo, ["greet", "jan", "-h=x"]),
        case(demo, ["greet", "jan", "--who="]),
        case(demo, ["greet", "jan", "--times="]),
    ]
    return cases


#: The tokens the tokenizer judges: every spelling form of doc-18 §2-§4.
SPAN = [
    "--times=3",
    "--times",
    "--json",
    "-y",
    "-h",
    "-5",
    "-.5",
    "-3.0e9",
    "-x",
    "--",
    "-",
    "--5",
    "--name=value=more",
    "a",
    "a=b",
    "-a=1",
    "--no-color",
    "greet",
    "--set=a=1",
    "--x=1",
    "-.x",
    "--=",
]


def _token_cases() -> list[dict[str, Any]]:
    """One case per raw token: what ``is_option`` says and how the token splits."""
    cases: list[dict[str, Any]] = []
    for token in SPAN:
        option = is_option(token)
        name: str | None = None
        value: str | None = None
        if option:
            name, sep, tail = token.partition("=")
            value = tail if sep else None
        cases.append(
            {"token": token, "option": option, "end": token == "--", "name": name, "value": value}  # noqa: S105
        )
    return cases


def _dump(document: Any) -> str:
    """The manifest text: two-space JSON, one final newline (ir_documents' own writer)."""
    return ir_documents._dump(document)


def document() -> str:
    """The grammar app's manifest, written by narthex like every other document."""
    return _dump(grammar().document(base=ROOT))


def cases() -> str:
    """The bind cases as fixture text."""
    return _dump({"cases": _bind_cases()})


def tokens() -> str:
    """The tokenize cases as fixture text."""
    return _dump({"cases": _token_cases()})


def all() -> dict[str, str]:
    """Every file this module produces: name to fixture text."""
    return {"grammar": document(), "cases": cases(), "tokens": tokens()}


def write_all() -> None:
    """Write every fixture file this module produces."""
    fixtures = Path(__file__).resolve().parent / "argv"
    fixtures.mkdir(exist_ok=True)
    for name, text in all().items():
        (fixtures / f"{name}.json").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    write_all()
