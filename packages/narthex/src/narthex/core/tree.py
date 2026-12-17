"""The command tree: what the root app's declarations resolve to.

Building the tree is where an app is validated: every group is asked for its
problems and every command for its dependencies', names are checked and
sub-apps are mounted. Each problem is located by the path it was found at, and
all of them are raised at once, as one ``StartupError``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from .declarations.group import CommandGroup, Mount
from .errors import StartupError
from .flattening import CommandEntry, CycleEntry, GroupEntry, MountEntry, expand_flattened
from .problems import Problem
from .vocabulary import RESERVED_ROOT_NAMES, valid_name

if TYPE_CHECKING:
    from .declarations.command import Command, Dependency
    from .declarations.command_hook import CommandHook


@dataclass
class Node:
    """One place in the tree: a command, or a group that may also be a command (``@group.cmd("")``)."""

    name: str
    path: tuple[str, ...]
    chain: tuple[CommandGroup[Any], ...]
    command: Command | None
    commands: dict[str, Node] = field(default_factory=lambda: {})
    apps: dict[str, Node] = field(default_factory=lambda: {})
    #: The before hooks of the group chain, in the order they run: root group first.
    before: tuple[CommandHook, ...] = ()
    #: The after hooks of the group chain, in the order they run: innermost group first.
    after: tuple[CommandHook, ...] = ()

    @property
    def is_app(self) -> bool:
        """True when this node has commands or sub-apps under it."""
        return bool(self.commands or self.apps)

    @property
    def summary(self) -> str:
        """One line on what this node is: its command's summary, else the first line of its group's help."""
        if self.command is not None and self.command.summary:
            return self.command.summary
        app = self.chain[-1]
        return app.help.split("\n", 1)[0] if app.help else ""


@dataclass
class _Namespace:
    """The visible commands and groups in one tree node, with their declaration origins."""

    commands: dict[str, Node] = field(default_factory=dict)
    apps: dict[str, Node] = field(default_factory=dict)
    command_origins: dict[str, tuple[object, Command, str]] = field(default_factory=dict)
    app_origins: dict[str, str] = field(default_factory=dict)


def build(root: CommandGroup[Any]) -> Node:
    """Resolve ``root`` and everything mounted under it; every declaration problem is reported at once."""
    problems: list[Problem] = []
    node = _group_node(root, root.name, (root.name,), (root,), (), (), (id(root),), problems)
    if problems:
        raise StartupError.of(problems)
    return node


def dependency_problems(command: Command) -> list[Problem]:
    """The problems of a command's dependencies and of whatever they depend on."""
    problems: list[Problem] = []
    done: set[int] = set()

    def visit(dependency: Dependency, chain: tuple[Any, ...]) -> None:
        if any(dependency.fn is other for other in chain):
            names = " -> ".join(getattr(item, "__name__", repr(item)) for item in (*chain, dependency.fn))
            problems.append(dependency.problem(f"dependencies form a cycle: {names}"))
            return
        if id(dependency.fn) in done:
            return
        done.add(id(dependency.fn))
        problems.extend(dependency.problems())
        for nested in dependency.dependencies():
            visit(nested, (*chain, dependency.fn))

    for dependency in command.dependencies:
        visit(dependency, ())
    return problems


def _group_node(
    group: CommandGroup[Any],
    name: str,
    path: tuple[str, ...],
    chain: tuple[CommandGroup[Any], ...],
    inherited_before: tuple[CommandHook, ...],
    inherited_after: tuple[CommandHook, ...],
    seen: tuple[int, ...],
    problems: list[Problem],
) -> Node:
    declared = group.declarations
    own_before = tuple(hook for hook in declared.hooks if hook.when == "before")
    own_after = tuple(hook for hook in declared.hooks if hook.when == "after")
    before = (*inherited_before, *own_before)
    after = (*own_after, *inherited_after)
    problems.extend(problem.under(path) for problem in group.problems())
    namespace = _Namespace()
    origin = object()
    group_source = f"group {' '.join(path)!r}"
    for command in declared.commands:
        _add_command(command, path, chain, before, after, namespace, origin, group_source, problems)
    for mount_index, mount in enumerate(declared.mounts, start=1):
        if mount.flatten:
            _flatten_group(
                mount.group,
                label=mount.name,
                source=f"flattened group {mount.group.name!r} (mount #{mount_index} {mount.name!r} under {group_source})",
                path=path,
                chain=chain,
                before=before,
                after=after,
                seen=seen,
                problems=problems,
                namespace=namespace,
            )
        else:
            _mount_group(
                mount,
                path=path,
                chain=chain,
                before=before,
                after=after,
                seen=seen,
                problems=problems,
                namespace=namespace,
                parent_source=f"{group_source} (mount #{mount_index} {mount.name!r})",
            )
    if declared.own is not None:
        problems.extend(problem.at(path) for problem in dependency_problems(declared.own))
    return Node(name, path, chain, declared.own, namespace.commands, namespace.apps, before, after)


def _command_declaration(command: Command, source: str) -> str:
    """Describe one declaration, including its function location when available."""
    description = f"command {command.name!r} declared in {source}"
    facts = command.facts
    if facts is None:
        return description
    details = [facts.qualname] if facts.qualname else []
    if facts.file is not None:
        location = facts.file
        if facts.line is not None:
            location += f":{facts.line}"
        details.append(location)
    return f"{description} ({', '.join(details)})" if details else description


def _add_command(
    command: Command,
    path: tuple[str, ...],
    chain: tuple[CommandGroup[Any], ...],
    before: tuple[CommandHook, ...],
    after: tuple[CommandHook, ...],
    namespace: _Namespace,
    origin: object,
    source: str,
    problems: list[Problem],
) -> None:
    """Add a command to this visible namespace and report conflicts instead of replacing a sibling."""
    command_name = command.name
    if command_name in namespace.commands:
        previous_origin, previous_command, previous_source = namespace.command_origins[command_name]
        if previous_origin is not origin:
            problems.append(
                Problem(
                    f"command {command_name!r} conflicts after flattening: "
                    f"{_command_declaration(previous_command, previous_source)} and {_command_declaration(command, source)}",
                    path,
                )
            )
        return  # duplicates within one group are already in that group's problems
    if command_name in namespace.apps:
        problems.append(
            Problem(
                f"{command_name!r} is both a command and a sub-app: "
                f"{_command_declaration(command, source)} conflicts with {namespace.app_origins[command_name]}",
                path,
            )
        )
    if not valid_name(command_name):
        problems.append(Problem(f"{command_name!r} is not a valid command name", path))
    if len(path) == 1 and command_name in RESERVED_ROOT_NAMES:
        problems.append(Problem(f"the name {command_name!r} is reserved", path))
    problems.extend(problem.at((*path, command_name)) for problem in dependency_problems(command))
    namespace.commands[command_name] = Node(command_name, (*path, command_name), chain, command, before=before, after=after)
    namespace.command_origins[command_name] = (origin, command, source)


def _mount_group(
    mount: Mount,
    *,
    path: tuple[str, ...],
    chain: tuple[CommandGroup[Any], ...],
    before: tuple[CommandHook, ...],
    after: tuple[CommandHook, ...],
    seen: tuple[int, ...],
    problems: list[Problem],
    namespace: _Namespace,
    parent_source: str,
) -> None:
    """Add a named child group to the tree."""
    mount_name = mount.name
    source = f"sub-app {mount_name!r} mounted under {parent_source}"
    if not valid_name(mount_name):
        problems.append(Problem(f"{mount_name!r} is not a valid sub-app name", path))
    if len(path) == 1 and mount_name in RESERVED_ROOT_NAMES and not mount.builtin:
        problems.append(Problem(f"the name {mount_name!r} is reserved", path))
    if mount_name in namespace.apps:
        problems.append(Problem(f"sub-app {mount_name!r} is mounted twice: {namespace.app_origins[mount_name]} and {source}", path))
    if mount_name in namespace.commands:
        _, command, command_source = namespace.command_origins[mount_name]
        problems.append(
            Problem(
                f"{mount_name!r} is both a command and a sub-app: {_command_declaration(command, command_source)} conflicts with {source}",
                path,
            )
        )
    if id(mount.group) in seen:
        problems.append(Problem(f"sub-app {mount_name!r} includes itself", path))
        return
    node = _group_node(
        mount.group,
        mount_name,
        (*path, mount_name),
        (*chain, mount.group),
        before,
        after,
        (*seen, id(mount.group)),
        problems,
    )
    if mount_name not in namespace.apps:
        namespace.apps[mount_name] = node
        namespace.app_origins[mount_name] = source


def _validate_flattened_group(group: CommandGroup[Any], label: str, path: tuple[str, ...], problems: list[Problem]) -> None:
    """Report why a group is not a plain namespace that may be spliced into its parent."""
    declared = group.declarations
    seen_names: set[str] = set()
    duplicate_names: set[str] = set()
    for command in declared.commands:
        if command.name in seen_names:
            duplicate_names.add(command.name)
        seen_names.add(command.name)
    duplicate_problems = {f"command {name!r} is declared twice" for name in duplicate_names}
    problems.extend(problem.under(path) for problem in group.problems() if problem.message not in duplicate_problems)
    if type(group) is not CommandGroup:
        problems.append(Problem(f"flattened group {label!r} must be a plain CommandGroup", path))
    if declared.own is not None:
        problems.append(Problem(f"flattened group {label!r} cannot declare its own command", path))
        problems.extend(problem.at(path) for problem in dependency_problems(declared.own))
    if declared.hooks:
        problems.append(Problem(f"flattened group {label!r} cannot declare hooks", path))
    if declared.renderers:
        problems.append(Problem(f"flattened group {label!r} cannot declare renderers", path))
    if group.mcp is not None:
        problems.append(Problem(f"flattened group {label!r} cannot set an MCP visibility policy", path))


def _flatten_group(
    group: CommandGroup[Any],
    *,
    label: str,
    source: str,
    path: tuple[str, ...],
    chain: tuple[CommandGroup[Any], ...],
    before: tuple[CommandHook, ...],
    after: tuple[CommandHook, ...],
    seen: tuple[int, ...],
    problems: list[Problem],
    namespace: _Namespace,
) -> None:
    """Splice a namespace-only group into its parent using the shared expansion."""
    for entry in expand_flattened(group, label=label, source=source, seen=seen):
        if isinstance(entry, CycleEntry):
            problems.append(Problem(f"flattened group {entry.label!r} includes itself", path))
        elif isinstance(entry, GroupEntry):
            _validate_flattened_group(entry.group, entry.label, path, problems)
        elif isinstance(entry, CommandEntry):
            command_source = entry.source if entry.source is not None else source
            _add_command(
                command=entry.command,
                path=path,
                chain=chain,
                before=before,
                after=after,
                namespace=namespace,
                origin=object(),
                source=command_source,
                problems=problems,
            )
        elif isinstance(entry, MountEntry):
            parent_source = entry.parent_source if entry.parent_source is not None else source
            _mount_group(
                entry.mount,
                path=path,
                chain=chain,
                before=before,
                after=after,
                seen=entry.seen,
                problems=problems,
                namespace=namespace,
                parent_source=parent_source,
            )
