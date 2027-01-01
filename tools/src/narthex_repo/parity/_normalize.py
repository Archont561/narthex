"""The declaration-provenance normalization the differential applies.

A recorded difference names a normalization and a channel; this module holds
the one normalization the harness has (``strip-locations``), the registry that
makes an unknown kind impossible to name silently, and the scope text each
report entry carries. The registry is the reason a difference file cannot
quietly do nothing: a kind that is not here is refused, and a kind that answers
nothing is reported as stale.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ._common import DECLARATION_LOCATIONS

if TYPE_CHECKING:
    from collections.abc import Callable


def _strip_declaration(value: Any, kind: str) -> Any:
    """Remove provenance from one declaration, and from its declaration children."""
    if not isinstance(value, dict):
        return value
    result = {key: item for key, item in value.items() if key not in DECLARATION_LOCATIONS[kind]}
    if kind == "command":
        for key, child_kind in (("depends", "dependency"), ("problems", "problem")):
            children = value.get(key)
            if isinstance(children, list):
                result[key] = [_strip_declaration(child, child_kind) for child in children]
    return result


def _strip_mount(value: Any) -> Any:
    """Normalize the descriptor carried by a command mount wrapper."""
    if not isinstance(value, dict):
        return value
    result = dict(value)
    if isinstance(value.get("command"), dict):
        result["command"] = _strip_declaration(value["command"], "command")
    return result


def _strip_node(value: Any) -> Any:
    """Walk only the structural children of an IR node."""
    if not isinstance(value, dict):
        return value
    result = dict(value)
    for key, kind in (("hooks", "hook"), ("renderers", "renderer"), ("problems", "problem")):
        children = value.get(key)
        if isinstance(children, list):
            result[key] = [_strip_declaration(child, kind) for child in children]
    if isinstance(value.get("command"), dict):
        result["command"] = _strip_declaration(value["command"], "command")
    commands = value.get("commands")
    if isinstance(commands, list):
        result["commands"] = [_strip_mount(child) for child in commands]
    apps = value.get("apps")
    if isinstance(apps, list):
        result["apps"] = [_strip_node(child) for child in apps]
    return result


def strip_locations(value: Any) -> Any:
    """Remove declaration provenance without touching schema or payload data.

    The IR has location fields on command, dependency, hook, renderer, and
    problem declarations. Walking those structural paths is deliberate: a
    recursive key filter would also delete `$defs.properties` entries and
    mappings such as an input default named `line` or `source`.
    """
    return _strip_node(value)


#: Every normalization a recorded difference may name.
NORMALIZATIONS: dict[str, Callable[[Any], Any]] = {"strip-locations": strip_locations}

#: The exact scope carried into every report entry for a normalization.
NORMALIZATION_SCOPES: dict[str, str] = {
    "strip-locations": (
        "Declaration provenance only: file/line/source on command, hook, and renderer "
        "declarations, and file/line on dependency and problem declarations. "
        "$defs, input defaults/choices, and payload mappings are preserved."
    )
}

__all__ = [
    "NORMALIZATIONS",
    "NORMALIZATION_SCOPES",
    "strip_locations",
]
