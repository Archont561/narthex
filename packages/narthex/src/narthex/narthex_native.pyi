"""Types for the private PyO3 extension built by maturin."""

import asyncio
from collections.abc import Awaitable
from typing import Any

class PyHost:
    def __init__(self, inner: Any) -> None: ...

class PyPlan: ...

def run(
    document: str,
    argv: list[str],
    *,
    env: dict[str, str] | None = None,
    version: str | None = None,
    host: PyHost,
    width: int = 80,
    tty: bool = False,
    interactive: bool = False,
    color: bool = False,
    unicode: bool = True,
    layout: str | None = None,
    event_loop: asyncio.AbstractEventLoop | None = None,
) -> dict[str, Any] | Awaitable[dict[str, Any]]: ...
def run_bound(
    document: str,
    path: list[str],
    values: str,
    options: str,
    *,
    env: dict[str, str] | None = None,
    host: PyHost,
    width: int = 80,
    tty: bool = False,
    interactive: bool = False,
    color: bool = False,
    unicode: bool = True,
    layout: str | None = None,
    report_failures: bool = True,
    event_loop: asyncio.AbstractEventLoop | None = None,
) -> dict[str, Any] | Awaitable[dict[str, Any]]: ...
def shutdown() -> None: ...
def cursor(document: str, argv: list[str]) -> str: ...
def inspect(document: str, argv: list[str], *, host: PyHost) -> str: ...
def version() -> str: ...
