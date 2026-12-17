"""The line a record is when nothing is going to lay it out: tab-separated, one record per line.

A CLI is usually read by another program, and the one format every program
already has a reader for is TSV: ``cut -f2``, ``awk -F'\\t'``, ``csv.reader`` with
a tab delimiter, a spreadsheet. A box drawn for a human is not that -- piping it
gives ``|----+|`` -- so the engine writes TSV whenever stdout is not a terminal.
``--json`` is unaffected: it is a different question with a different answer.

The rules are the ones a TSV has to have to be readable:

- one record is one line, and its fields are its values in declaration order;
- a header line names them, unless the caller asked for no header;
- a tab or a newline inside a value is written as an escape, because a field is
  separated by a tab and a record by a newline, and a value may contain either;
- a nested value is written the way a table cell writes it (``inline``),
  so a list is ``a, b`` and a record is ``k=v, k2=v2``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from .shapes import as_mapping, inline, scalar

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

#: What a tab and a newline become inside a field, in the order they are replaced.
ESCAPES = ((("\\", "\\\\")), (("\t", "\\t")), (("\n", "\\n")), (("\r", "\\r")))


def field(value: Any) -> str:
    """One TSV field: the value on one line, with the characters a TSV cannot hold escaped.

    ``None`` is an empty field and not the word ``null``, which is what ``inline``
    writes for a JSON-shaped cell: a column a record does not have is empty in
    every TSV a consumer will meet, and ``sort`` and ``cut`` agree.
    """
    text = "" if value is None else inline(value)
    for char, replacement in ESCAPES:
        text = text.replace(char, replacement)
    return text


def row(values: Sequence[Any]) -> str:
    """One TSV line."""
    return "\t".join(field(value) for value in values)


def records(value: Any, *, header: bool = True, columns: Sequence[str] | None = None) -> str | None:
    """``value`` as TSV, or ``None`` when it is not something a TSV can say.

    A sequence of records is a table: one line per record, its fields in the
    order the first record declares them, under a header, and a column the
    caller named that no record has is empty rather than missing. A **single**
    record is ``name<TAB>value`` a line -- the shape ``env`` and ``docker
    inspect`` have -- so that a caller always holds the names of what it is
    reading. A sequence of sequences is a table without a header. A sequence of
    scalars is one value per line. Anything else returns ``None``, and the
    caller falls back to its own view.
    """
    if scalar(value) is not None:
        return None  # a value with a codec is text of its own: "it is a record" would lose the codec
    mapping = as_mapping(value)
    if mapping is not None:
        # One record is ``name<TAB>value`` a line: a bare row of values would leave a
        # caller holding ``amount<TAB>state`` values with no idea which column is which.
        return "\n".join(row([name, item]) for name, item in mapping.items())
    if not isinstance(value, (list, tuple, set, frozenset)):
        return None
    items: list[Any] = list(cast("Iterable[Any]", value))
    if not items:
        return ""
    mappings = [None if scalar(item) is not None else as_mapping(item) for item in items]
    if all(mapping is not None for mapping in mappings):
        found = [mapping for mapping in mappings if mapping is not None]
        names = list(columns) if columns else list(found[0])
        lines = [row([mapping.get(name) for name in names]) for mapping in found]
        return "\n".join([row(names), *lines] if header else lines)
    if all(scalar(item) is not None or inline(item) for item in items) and not any(isinstance(item, (list, tuple)) for item in items):
        return "\n".join(field(item) for item in items)
    if all(isinstance(item, (list, tuple)) for item in items):
        return "\n".join(row(list(item)) for item in items)
    return None
