"""Types for the private PyO3 extension built by maturin."""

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
) -> dict[str, Any]: ...
def version() -> str: ...
