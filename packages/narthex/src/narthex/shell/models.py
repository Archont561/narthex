"""The records of the shell service: what a half-typed line completes to."""

from __future__ import annotations

from dataclasses import dataclass

#: The directive that lets the shell offer file names beside the candidates.
FILE = ":file"
#: The directive that stops the shell from falling back to file names.
NONE = ":none"


@dataclass(frozen=True)
class Completion:
    """What a half-typed line completes to: the candidates as ``(value, description)``, and the directive for the shell.

    The directive is the first line ``<app> __complete`` prints. It is
    ``:file`` when the word is the value of a path-like input, so that the
    shell offers file names too, and ``:none`` otherwise, so that a shell which
    would fall back to file names does not.
    """

    candidates: list[tuple[str, str]]
    directive: str = NONE
