"""``Depends``: a dependency declared at the use site, FastAPI style.

A parameter default of ``Depends(callable)`` says who provides the value. The
dependency may be a plain function, an ``async def``, a generator (or async
generator) whose ``yield`` produces the value and whose code after the yield
runs when the command finishes, or a class, which is constructed once per
invocation from its ``__init__`` and whose instance is the value. Dependencies
are resolved depth-first and cached once per invocation; ``use_cache=False``
asks for a fresh instance.

A ``Field(default_factory=callable)`` is resolved the same way, so the initial
value of an input that was not given may be one that needs the context.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable


class Depends:
    """``store: Store = Depends(get_store)``.

    The dependency is a function or a class: a class is constructed from its
    ``__init__``, which takes the context and other dependencies the same way.
    """

    __slots__ = ("dependency", "use_cache")

    dependency: Callable[..., Any]
    use_cache: bool

    def __new__(cls, dependency: Callable[..., Any], *, use_cache: bool = True) -> Any:
        """The marker is typed ``Any``, so it can be the default of a parameter of any type."""
        if not callable(dependency):
            raise TypeError("Depends() needs a callable")
        self = super().__new__(cls)
        self.dependency = dependency
        self.use_cache = use_cache
        return self

    def __repr__(self) -> str:
        name = getattr(self.dependency, "__name__", repr(self.dependency))
        return f"Depends({name})"
