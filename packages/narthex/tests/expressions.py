"""Evaluate the deliberately small expression language used in Gherkin examples."""

from __future__ import annotations

import ast
import enum

_SAFE_NAMES: dict[str, object] = {
    "bool": bool,
    "bytes": bytes,
    "dict": dict,
    "float": float,
    "int": int,
    "list": list,
    "set": set,
    "str": str,
    "tuple": tuple,
}
_SAFE_CALLS = frozenset(_SAFE_NAMES.values())


def evaluate_expression(expression: str, names: dict[str, object]) -> object:
    """Evaluate literals, named types and values, enum members, and simple constructors.

    Feature files are data, not Python programs. The examples need constructors
    such as ``Decimal("1.50")``, type expressions such as ``list[int]``, and
    enum members such as ``State.open``; they do not need arbitrary code
    execution. Reject every syntax form outside that small vocabulary.
    """
    return _evaluate(ast.parse(expression, mode="eval").body, names)


def _evaluate(node: ast.expr, names: dict[str, object]) -> object:
    """Evaluate one permitted expression node by its exact AST class."""
    handler = _EVALUATORS.get(type(node))
    if handler is None:
        raise ValueError(f"{type(node).__name__} is not allowed in an example")
    return handler(node, names)


def _constant(node: ast.Constant, names: dict[str, object]) -> object:
    return node.value


def _name(node: ast.Name, names: dict[str, object]) -> object:
    if node.id in names:
        return names[node.id]
    if node.id in _SAFE_NAMES:
        return _SAFE_NAMES[node.id]
    raise ValueError(f"unknown example name {node.id!r}")


def _sequence(node: ast.expr, names: dict[str, object]) -> object:
    """Evaluate a list, tuple or set literal."""
    values = [_evaluate(item, names) for item in node.elts]
    if isinstance(node, ast.List):
        return values
    if isinstance(node, ast.Tuple):
        return tuple(values)
    return set(values)


def _mapping(node: ast.Dict, names: dict[str, object]) -> object:
    """Evaluate a dictionary literal without unpacking."""
    if any(key is None for key in node.keys):
        raise ValueError("dictionary unpacking is not allowed in an example")
    return {_evaluate(key, names): _evaluate(value, names) for key, value in zip(node.keys, node.values, strict=True)}


def _unary(node: ast.UnaryOp, names: dict[str, object]) -> object:
    """Apply a numeric sign to a literal number."""
    value = _evaluate(node.operand, names)
    if not isinstance(value, (int, float, complex)):
        raise ValueError("a numeric sign needs a number in an example")
    if isinstance(node.op, ast.UAdd):
        return value
    if isinstance(node.op, ast.USub):
        return -value
    raise ValueError("only numeric signs are allowed in an example")


def _attribute(node: ast.Attribute, names: dict[str, object]) -> object:
    """Resolve only a named member of a named enum class."""
    owner = _evaluate(node.value, names)
    if isinstance(owner, type) and issubclass(owner, enum.Enum) and node.attr in owner.__members__:
        return owner.__members__[node.attr]
    raise ValueError("only enum members may be attributes in an example")


def _subscript(node: ast.Subscript, names: dict[str, object]) -> object:
    """Subscript a type expression or ``typing.Literal``."""
    owner = _evaluate(node.value, names)
    if not isinstance(owner, type) and owner is not names.get("Literal"):
        raise ValueError("only types and Literal may be subscripted in an example")
    return owner[_evaluate(node.slice, names)]  # type: ignore[index]


def _call(node: ast.Call, names: dict[str, object]) -> object:
    """Call only a safe builtin or a constructor explicitly named for the feature."""
    function = _evaluate(node.func, names)
    named_constructor = isinstance(function, type) and any(function is value for value in names.values())
    if function not in _SAFE_CALLS and not named_constructor:
        raise ValueError("only named constructors may be called in an example")
    if any(keyword.arg is None for keyword in node.keywords):
        raise ValueError("keyword unpacking is not allowed in an example")
    args = [_evaluate(argument, names) for argument in node.args]
    kwargs = {keyword.arg: _evaluate(keyword.value, names) for keyword in node.keywords}
    return function(*args, **kwargs)  # type: ignore[operator]


_EVALUATORS = {
    ast.Constant: _constant,
    ast.Name: _name,
    ast.List: _sequence,
    ast.Tuple: _sequence,
    ast.Set: _sequence,
    ast.Dict: _mapping,
    ast.UnaryOp: _unary,
    ast.Attribute: _attribute,
    ast.Subscript: _subscript,
    ast.Call: _call,
}
