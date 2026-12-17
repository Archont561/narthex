"""What the test modules share: where the project is, and the shape of the helpers a fixture hands to a test."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple, Protocol

from hypothesis import strategies as st

if TYPE_CHECKING:
    from collections.abc import Mapping

    from hypothesis.strategies import SearchStrategy

    from narthex import App

ROOT = Path(__file__).resolve().parents[1]
"""The project: the directory that holds ``src/``, ``tests/`` and ``features/``."""

SRC = os.pathsep.join((str(ROOT / "src"), str(ROOT.parent / "narthex" / "src")))
"""The import root of the package: what a subprocess needs on ``PYTHONPATH``.

``ROOT`` itself is not importable: ``narthex`` lives under ``src/``. A test that
handed ``ROOT`` to a subprocess passed only on a machine where the *old* tree
happened to be pip-installed, which is the one thing a gate must never rely on.
"""

JSON: SearchStrategy[Any] = st.recursive(
    st.none() | st.booleans() | st.integers() | st.floats(allow_nan=False, allow_infinity=False) | st.text(),
    lambda children: st.lists(children) | st.dictionaries(st.text(), children),
)
"""Any value JSON has."""

RECORD: SearchStrategy[Any] = (
    st.booleans() | st.integers() | st.floats(allow_nan=False, allow_infinity=False) | st.text() | st.lists(JSON) | st.dictionaries(st.text(), JSON)
)
"""Any record a command may return: what JSON has, other than ``null``, which is no record at all."""


class Run(Protocol):
    """Run one command line of an app in-process: ``(exit code, records, stdout, stderr)``."""

    def __call__(
        self,
        app: App[Any],
        *argv: str,
        stdin: str = "",
        env: Mapping[str, str] | None = None,
        interactive: bool = False,
        cwd: str | Path = ".",
        width: int | None = None,
    ) -> tuple[int, list[Any], str, str]: ...


@dataclass
class Sandbox:
    """A directory of its own: what is imported from there is forgotten afterwards."""

    tmp: Path

    def project(self, files: Mapping[str, str]) -> Path:
        """Write ``files`` into the sandbox and return its directory."""
        for relative, text in files.items():
            path = self.tmp / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        return self.tmp

    def load(self, target: str, path: Path | None = None) -> App[Any]:
        """The app that ``target`` names, looked up in the sandbox unless ``path`` says otherwise."""
        from narthex_tools.cli.services.load import load_app

        return load_app(target, path=self.tmp if path is None else path)


def says(text: str, said: str) -> bool:
    """Whether ``said`` is in ``text``, however the terminal wrapped the lines between its words."""
    return " ".join(said.split()) in " ".join(text.split())


class Result(NamedTuple):
    """What one command line produced: its exit code, its records, and what it wrote out and to stderr."""

    code: int
    records: list[Any]
    out: str
    err: str
