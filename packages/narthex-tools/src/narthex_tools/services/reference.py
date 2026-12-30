"""The command reference of an app, rendered from its IR: what ``narthex docs`` writes.

A reference is derived, never authored: every heading, flag, default and location
comes from the document ``narthex ir`` prints, so the page cannot drift from the
code without the document drifting first. The IR is the same one a second engine or a
generated client reads, which is why this module reads a mapping and not an
``App``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence


def _anchor(path: Sequence[str]) -> str:
    """The heading anchor of one command: its words, joined, as GitHub spells them."""
    return "-".join(path).replace("_", "-").lower()


def _code(text: Any) -> str:
    """``text`` in a code span, with the fence widened if it holds a backtick itself."""
    written = str(text)
    fence = "`"
    while fence in written:
        fence += "`"
    return f"{fence} {written} {fence}" if fence != "`" else f"`{written}`"


def _usage(path: Sequence[str], descriptor: Mapping[str, Any]) -> str:
    """The usage line of one command, as it is typed."""
    words = ["narthex", *path[1:]]
    for param in descriptor.get("params", ()):
        if param["positional"]:
            words.append(f"[{param['name']}]" if not param["required"] else f"<{param['name']}>")
    if any(not param["positional"] for param in descriptor.get("params", ())):
        words.append("[options]")
    return " ".join(words)


def _params(descriptor: Mapping[str, Any], *, positional: bool) -> list[str]:
    """The rows of one table: the positional inputs, or the options."""
    rows: list[str] = []
    for param in descriptor.get("params", ()):
        if bool(param["positional"]) is not positional:
            continue
        spelling = _code(param["name"]) if positional else _code(param["flag"])
        rows.append(
            "| "
            + " | ".join(
                [
                    spelling,
                    _code(param["type"] or "any"),
                    _default(param),
                    _required(param),
                    param["help"] or "—",
                ]
            )
            + " |"
        )
    return rows


def _default(param: Mapping[str, Any]) -> str:
    """What the input is worth when the line does not name it."""
    if param.get("secret"):
        return "—"
    default = param.get("default")
    if default is None:
        return "—"
    if default is True:
        return "on"
    if default is False:
        return "off"
    return _code(default)


def _required(param: Mapping[str, Any]) -> str:
    """Whether the line must name it."""
    return "yes" if param["required"] else "no"


def _section(path: Sequence[str], descriptor: Mapping[str, Any]) -> list[str]:
    """The whole section of one command: its heading, usage, prose, inputs and where it lives."""
    lines = [f"### {_code(' '.join(path))}", ""]
    summary = descriptor.get("summary")
    description = descriptor.get("description")
    if summary:
        lines += [summary, ""]
    if description:
        lines += [description, ""]
    lines += ["```console", f"$ {_usage(path, descriptor)}", "```", ""]
    positionals = _params(descriptor, positional=True)
    if positionals:
        lines += ["| Argument | Type | Default | Required | Help |", "| --- | --- | --- | --- | --- |", *positionals, ""]
    options = _params(descriptor, positional=False)
    if options:
        lines += ["| Option | Type | Default | Required | Help |", "| --- | --- | --- | --- | --- |", *options, ""]
    if not positionals and not options:
        lines += ["No inputs.", ""]
    if descriptor.get("depends"):
        asked = ", ".join(_code(item["name"]) for item in descriptor["depends"])
        lines += [f"Depends on {asked}.", ""]
    located = descriptor.get("file")
    if located:
        lines += [f"Defined at `{located}:{descriptor.get('line', 0)}`.", ""]
    return lines


def reference(document: Mapping[str, Any]) -> str:
    """The Markdown reference of ``document``: an overview, then one section per command.

    The first table is every command path in the order the tree is walked, so it
    doubles as the table of contents; the sections that follow hold the inputs each
    one takes.
    """
    name = str(document.get("name", "app"))
    lines = [f"# {name}", ""]
    help_text = document.get("help")
    if help_text:
        lines += [help_text, ""]
    commands: list[tuple[tuple[str, ...], Mapping[str, Any]]] = []

    def collect(node: Mapping[str, Any], path: tuple[str, ...]) -> None:
        own = node.get("command")
        if own is not None:
            commands.append((path, own))
        for child in (*node.get("commands", ()), *node.get("apps", ())):
            collect(child, (*path, str(child["name"])))

    collect(document, (name,))
    if not commands:
        lines += ["This app declares no commands.", ""]
        return "\n".join(lines).rstrip() + "\n"
    lines += [
        f"{len(commands)} command(s).",
        "",
        "| Command | Summary |",
        "| --- | --- |",
    ]
    for path, descriptor in commands:
        summary = (descriptor.get("summary") or "—").replace("|", "\\|")
        lines.append(f"| [{_code(' '.join(path))}](#{_anchor(path)}) | {summary} |")
    lines.append("")
    for path, descriptor in commands:
        lines += _section(path, descriptor)
    return "\n".join(lines).rstrip() + "\n"
