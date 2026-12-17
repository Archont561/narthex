"""The shared expansion of a flattened group into commands and named child groups.

The resolved command tree and the serialized IR both need the same splice:
flattened groups do not add a visible node, while their named child groups do.
This module owns that traversal; callers decide whether to validate or serialize
what it yields.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Iterator

    from .declarations.command import Command
    from .declarations.group import CommandGroup, Mount


@dataclass(frozen=True)
class GroupEntry:
    """A flattened group to validate before its contents are visited."""

    group: CommandGroup[Any]
    label: str


@dataclass(frozen=True)
class CommandEntry:
    """A command declared directly by one of the flattened groups."""

    command: Command
    source: str | None


@dataclass(frozen=True)
class MountEntry:
    """A named child group, which remains visible beneath the containing group."""

    mount: Mount
    parent_source: str | None
    seen: tuple[int, ...]


@dataclass(frozen=True)
class CycleEntry:
    """A flattened mount that points to a group already on the current path."""

    label: str


FlattenedEntry = GroupEntry | CommandEntry | MountEntry | CycleEntry


def expand_flattened(
    group: CommandGroup[Any],
    *,
    label: str,
    source: str | None,
    seen: tuple[int, ...],
) -> Iterator[FlattenedEntry]:
    """Yield one flattened splice in declaration order, without descending into named mounts.

    ``source`` is carried for startup diagnostics; the IR reader does not need
    diagnostics and may pass ``None``. ``seen`` contains the groups on the
    enclosing tree path, so a flattened cycle is yielded once and not recursed.
    """
    if id(group) in seen:
        yield CycleEntry(label)
        return

    flattened_seen = (*seen, id(group))
    yield GroupEntry(group, label)
    declared = group.declarations
    for command in declared.commands:
        yield CommandEntry(command, source)

    for mount_index, mount in enumerate(declared.mounts, start=1):
        if mount.flatten:
            nested_source = None
            if source is not None:
                nested_source = f"{source} -> flattened group {mount.group.name!r} (mount #{mount_index} {mount.name!r})"
            yield from expand_flattened(
                mount.group,
                label=mount.name,
                source=nested_source,
                seen=flattened_seen,
            )
        else:
            parent_source = None if source is None else f"{source} (mount #{mount_index} {mount.name!r})"
            yield MountEntry(mount, parent_source, flattened_seen)
