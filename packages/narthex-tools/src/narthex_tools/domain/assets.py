"""Keyed project assets and the neutral provider contract.

The registry is built by ``narthex-tools`` from a ``NarthexProject``. It does not
import the application; callers can inject the resulting provider into an
application-specific context without making runtime ``narthex`` depend on
``narthex_tools``. Static registries never scan; filesystem discovery is an
explicit, separate operation.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from pathlib import Path

    from .models import NarthexProject


@dataclass(frozen=True)
class Asset:
    """One asset addressed by its canonical project-relative key."""

    key: str
    path: Path

    def read_text(self) -> str:
        """Read the asset as UTF-8 text."""
        return self.path.read_text(encoding="utf-8")

    def read_bytes(self) -> bytes:
        """Read the asset without text decoding."""
        return self.path.read_bytes()


@runtime_checkable
class AssetProvider(Protocol):
    """The structural port an application can expose through its own context."""

    def __getitem__(self, key: str) -> Asset:
        """Return the asset identified by ``key``."""
        ...

    def get(self, key: str) -> Asset:
        """Return the asset identified by ``key``, raising ``KeyError`` if absent."""
        ...


@dataclass(frozen=True)
class AssetRegistry:
    """A read-only mapping of canonical asset keys to asset locations."""

    assets: Mapping[str, Asset] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if isinstance(self.assets, Mapping):
            object.__setattr__(self, "assets", MappingProxyType(dict(self.assets)))

    def __getitem__(self, key: str) -> Asset:
        try:
            return self.assets[key]
        except (KeyError, TypeError):
            raise KeyError(f"unknown asset {key!r}") from None

    def get(self, key: str) -> Asset:
        """Return an asset by key, with the same missing-key behavior as indexing."""
        return self[key]

    def keys(self) -> tuple[str, ...]:
        """The canonical keys in insertion order."""
        return tuple(self.assets)

    @classmethod
    def from_project(cls, project: NarthexProject) -> AssetRegistry:
        """Build a registry from declared asset keys, without discovering files."""
        project.validate()
        if project.assets is None:
            return cls()
        root = project.path / project.assets.root
        return cls({key: Asset(key, root / key) for key in project.assets.files})

    @classmethod
    def discover(cls, project: NarthexProject) -> AssetRegistry:
        """Build a registry from declared keys plus files below an optional asset root.

        Discovery is explicit: ``from_project`` remains the static, no-scan operation.
        Declared keys keep their order; newly discovered keys are sorted POSIX paths.
        """
        project.validate()
        if project.assets is None:
            return cls()
        root = project.path / project.assets.root
        keys = list(project.assets.files)
        if root.is_dir():
            discovered = sorted(path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file())
            keys.extend(key for key in discovered if key not in project.assets.files)
        return cls({key: Asset(key, root / key) for key in keys})


__all__ = ["Asset", "AssetProvider", "AssetRegistry"]
