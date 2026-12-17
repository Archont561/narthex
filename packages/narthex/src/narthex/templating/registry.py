"""Lightweight registry for templates owned by optional companion packages.

The registry has no dependency on Jinja2. Tools can declare their template
package as soon as they are imported while keeping template rendering lazy for
applications that do not install the templates extra.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping

_PACKAGES: dict[str, str] = {}


def register_builtins(packages: Mapping[str, str]) -> None:
    """Register template namespaces owned by a companion package."""
    for namespace, package in packages.items():
        if not namespace or not package:
            raise ValueError("template namespaces and package names must be non-empty")
        _PACKAGES[namespace] = package


def packages() -> Mapping[str, str]:
    """Return a snapshot of the registered namespace-to-package mappings."""
    return dict(_PACKAGES)
