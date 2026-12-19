"""The command: a function, and what its signature declares.

A command is a function. Its parameters become *slots*: an input (an argument or
an option), a dependency (``Depends`` in the default position) or the context
(annotated with the app's ``AppContext`` subclass). Nothing else is registered.

``Command``, ``Input`` and ``Dependency`` are the shapes a
command is made of; each is reflected once, when it is declared, and answers
for itself: what is wrong with it, what it is as IR, what the linter finds.
"""

from __future__ import annotations

import inspect
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ClassVar, Literal

from ..reflect import base, choices_of, is_context, is_plan, is_sequence, is_stream, item_type, type_name
from ..secret import is_secret_field, redacted
from ..vocabulary import GLOBAL_ALIASES, GLOBAL_SWITCHES, GLOBAL_VALUE_FLAGS, flag_name, kebab
from .base import Declaration, Shape, plain
from .depends import Depends
from .field import UNSET, FieldInfo, annotated_field, field_info

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from pathlib import Path

    from ..problems import Problem
    from .group import CommandGroup


@dataclass(frozen=True)
class Input(Shape):
    """One input of a command, derived from its signature."""

    kind: ClassVar[str] = "input"
    name: str
    type: Any
    positional: bool
    required: bool
    default: Any
    default_factory: Callable[..., Any] | None
    flag: str | None
    choices: tuple[Any, ...] | None
    repeatable: bool
    negatable: bool
    help: str | None
    prompt: str | None
    secret: bool
    convert: Callable[[str], Any] | None
    validate: Callable[[Any], Any] | None
    complete: Callable[..., Any] | None = None
    env: str | None = None
    declared: str = "plain"
    """Which name declared it: ``Option``, ``Argument``, ``Field``, or ``plain`` when it used none."""
    variadic: bool = False
    """True for a positional that takes every word left on the line: ``args: list[str]``.

    It must be the last positional, and it is what a command that wraps another
    tool is made of: ``myapp docker ps -a`` hands ``ps -a`` to ``docker``.
    """

    @property
    def what(self) -> str:
        """How messages name this input: ``--state`` or ``<month>``."""
        return self.flag or f"<{self.name}>"

    def fields(self) -> dict[str, Any]:
        """The fields of this input in IR JSON, beside the common ones."""
        return {
            "type": type_name(self.type),
            "positional": self.positional,
            "flag": self.flag,
            "required": self.required,
            "default": None if self.default_factory is not None else redacted(plain(self.default)),
            "choices": [plain(choice) for choice in self.choices] if self.choices is not None else None,
            "help": self.help,
            "prompt": self.prompt,
            "secret": self.secret,
            "env": self.env,
            "declared": self.declared,
            "variadic": self.variadic,
        }


def _positional(has_default: bool, kind: Any, item: Any, info: FieldInfo | None) -> bool:
    """True when a parameter is typed by position rather than after a flag.

    ``Argument()`` in the default position with nothing in it is the way to
    declare a required positional when ``Annotated`` cannot be used, so it
    counts as no initial value. ``Field()`` and ``Option()`` are not: a
    ``Field(convert=...)`` without a default is still the option its author has
    always written, and ``Option()`` without one is refused a few lines later.
    """
    if info is not None and info.declared.name == "Argument" and info.default is UNSET and info.default_factory is None:
        bare = True
    else:
        bare = not has_default
    return bare and kind is not inspect.Parameter.KEYWORD_ONLY and item is not bool


def _field(info: Any, name: str) -> Any:
    """One property of an input declared with ``Field(...)``, or ``None`` when it was declared without one."""
    return getattr(info, name, None)


class Dependency(Declaration):
    """One ``Depends(callable)``: who provides a value to a handler.

    A dependency takes the context or other dependencies, not inputs; anything
    else is in ``problems()``. It may be a plain function, an ``async def``, a
    generator whose ``yield`` produces the value, or a class, which is
    constructed from its ``__init__``.
    """

    kind = "dependency"

    def __init__(
        self,
        fn: Callable[..., Any],
        *,
        use_cache: bool = True,
        is_ctx: Callable[[Any], bool] = is_context,
        is_plan: Callable[[Any], bool] = is_plan,
    ) -> None:
        super().__init__(fn)
        self.use_cache = use_cache
        self._is_ctx = is_ctx
        self._is_plan = is_plan

    def problems(self) -> list[Problem]:
        """What stops this dependency from being declared."""
        if not callable(self.fn):
            return [self.problem(f"dependency {self.name} is not callable")]
        # `Declaration.__init__` records a signature it could not read instead of
        # raising, so this is a real branch -- and a checker that thinks `signature` is
        # always a `Signature` is what `Signature | None` is declared for.
        signature: inspect.Signature | None = self.signature
        if signature is None:
            return [self.problem(f"dependency {self.name}: cannot read its signature ({self.signature_error})")]
        hints = self.hints or {}
        problems: list[Problem] = []
        for param in signature.parameters.values():
            if param.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
                problems.append(self.problem(f"dependency {self.name}: *{param.name} and **{param.name} are not supported"))
            elif param.default is inspect.Parameter.empty and not self._is_ctx(hints.get(param.name)) and not self._is_plan(hints.get(param.name)):
                problems.append(
                    self.problem(
                        f"dependency {self.name}: parameter {param.name!r} has no default; "
                        "a dependency takes the context or other dependencies, not inputs"
                    )
                )
        return problems

    def dependencies(self) -> tuple[Dependency, ...]:
        """The dependencies this dependency itself asks for."""
        signature = self.signature
        if signature is None:
            return ()
        return tuple(
            Dependency(param.default.dependency, use_cache=param.default.use_cache, is_ctx=self._is_ctx, is_plan=self._is_plan)
            for param in signature.parameters.values()
            if isinstance(param.default, Depends)
        )

    def fields(self) -> dict[str, Any]:
        """The fields of this dependency in IR JSON, beside the common ones."""
        return {"use_cache": self.use_cache}


SlotKind = Literal["input", "depends", "ctx", "plan"]


@dataclass(frozen=True)
class Slot:
    """One parameter of the handler: an input, a dependency, the context or the plan."""

    name: str
    kind: SlotKind
    positional_only: bool
    input: Input | None = None
    dependency: Dependency | None = None


class Command(Declaration):
    """One ``@group.cmd`` function: its inputs, its dependencies, its context and plan slots and what it returns.

    The signature is reflected once, here. Whatever is wrong with it is in
    ``problems()`` and the command has no slots; what is right is in ``slots``,
    which is what the parser, the prompts, the help and the engine read.
    """

    kind = "command"

    def __init__(
        self,
        fn: Callable[..., Any],
        *,
        name: str | None = None,
        mcp: bool | None = None,
        builtin: bool = False,
        is_ctx: Callable[[Any], bool] = is_context,
        is_plan: Callable[[Any], bool] = is_plan,
        own: bool = False,
    ) -> None:
        super().__init__(fn, name=name or kebab(getattr(fn, "__name__", "command")))
        self.mcp = mcp
        self.builtin = builtin
        self.own = own
        self._is_ctx = is_ctx
        self._is_plan = is_plan
        summary, _, description = (inspect.getdoc(fn) or "").partition("\n")
        self.summary = summary.strip()
        self.description = description.strip()
        self._problems: list[Problem] = []
        self.slots: tuple[Slot, ...] = ()
        self._reflect()

    def _misplaced(self, name: str, info: FieldInfo | None, positional: bool, flag: str | None) -> str | None:
        """What is wrong with the name this input was declared by, or ``None`` when it fits where it stands.

        ``Option`` declares a value typed after its flag and ``Argument`` one
        typed by position; the other of the two is named when they disagree.
        ``Field`` fits either, and is what a settings model uses -- the linter
        says so to a handler, so a new one picks a side.
        """
        if info is None:
            return None
        declared = info.declared.name
        if declared == "Option" and positional:
            return f"Option(...) declares a value typed after {name!r}, but {name!r} would be positional: use Argument"
        if declared == "Argument" and not positional:
            return f"Argument(...) declares a value typed by position, but {name!r} would be {flag}: use Option"
        return None

    def _yields_a_shape(self, hints: Mapping[str, Any]) -> bool:
        """True when a generator handler annotates what one record is: ``Iterator[X]`` or ``AsyncIterator[X]``."""
        annotation = hints.get("return")
        return annotation is not None and is_stream(annotation)

    def _reflect(self) -> None:
        """Read the signature into slots; every way it cannot be a handler is a problem.

        The signature *is* checked, and it is checked where the object is made: a
        ``Command`` without one never reaches here, because ``Declaration.__init__``
        refuses it. Restating the check against a local would be a branch a checker can
        see is dead, and a dead branch is a claim that something is guarded when it is
        not.
        """
        label = getattr(self.fn, "__name__", repr(self.fn))
        hints = self.hints
        if hints is None:
            self._problems.append(self.problem(f"cannot resolve the annotations of {label}"))
            return
        signature = self.signature
        if signature is None:
            self._problems.append(self.problem(f"cannot read the signature of {label} ({self.signature_error})"))
            return
        problems: list[Problem] = []
        if (inspect.isgeneratorfunction(self.fn) or inspect.isasyncgenfunction(self.fn)) and not self._yields_a_shape(hints):
            problems.append(self.problem("a handler that yields must annotate its return as the shape each record is: Iterator[Invoice], not None"))
        slots: list[Slot] = []
        flags: set[str] = set()
        for p in signature.parameters.values():
            if p.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
                problems.append(self.problem("a handler may not take *args or **kwargs"))
                continue
            ann = hints.get(p.name, Any)
            positional_only = p.kind is inspect.Parameter.POSITIONAL_ONLY
            if isinstance(p.default, Depends):
                marker: Depends = p.default
                slots.append(
                    Slot(
                        p.name,
                        "depends",
                        positional_only,
                        dependency=Dependency(marker.dependency, use_cache=marker.use_cache, is_ctx=self._is_ctx),
                    )
                )
                continue
            if self._is_ctx(ann):
                slots.append(Slot(p.name, "ctx", positional_only))
                continue
            if self._is_plan(ann):
                slots.append(Slot(p.name, "plan", positional_only))
                continue
            slot = self._input_slot(p, ann, positional_only, flags, problems)
            if slot is not None:
                slots.append(slot)
        problems.extend(self.problem(problem.message) for problem in self.returns.problems())
        self._problems.extend(problems)
        if not problems:
            self.slots = tuple(slots)

    def _input_slot(self, p: inspect.Parameter, ann: Any, positional_only: bool, flags: set[str], problems: list[Problem]) -> Slot | None:
        """The slot of one input parameter, with whatever is wrong with it going into ``problems``."""
        info = field_info(p.default)
        has_default = p.default is not inspect.Parameter.empty
        if info is None and not has_default:
            info = annotated_field(ann)  # a positional declares itself in its annotation
        required = not has_default or (info is not None and info.default is UNSET and info.default_factory is None)
        default = UNSET
        if not required:
            default = info.default if info is not None else p.default
        factory = info.default_factory if info is not None else None
        b = base(ann)
        repeatable = is_sequence(b)
        item = item_type(b) if repeatable else b
        positional = _positional(has_default, p.kind, item, info)
        # A positional that is a sequence takes every word left on the line; a
        # sequence after a flag takes one word per occurrence. The two are
        # different inputs spelled the same way, and until now the first was
        # silently the second, so `args: list[str]` took one word and refused
        # the rest.
        variadic = positional and repeatable
        if variadic:
            # "the rest of the line" is a list that may be empty, so it can never be
            # missing: a command that takes `args: list[str]` runs with no words at all.
            # A factory rather than a shared list: no call may see another's words.
            required = False
            default = UNSET
            factory = list
        flag = None if positional else flag_name(p.name)
        misplaced = self._misplaced(p.name, info, positional, flag)
        if misplaced is not None:
            problems.append(self.problem(misplaced))
        if flag is not None:
            if flag in GLOBAL_SWITCHES or flag in GLOBAL_ALIASES or flag in GLOBAL_VALUE_FLAGS:
                problems.append(self.problem(f"input {p.name!r} would become {flag}, which is a root flag"))
            if flag in flags:
                problems.append(self.problem(f"two inputs become {flag}"))
            flags.add(flag)
        return Slot(
            p.name,
            "input",
            positional_only,
            input=Input(
                name=p.name,
                type=ann,
                positional=positional,
                required=required,
                default=default,
                default_factory=factory,
                flag=flag,
                choices=None if item is bool else choices_of(item),
                repeatable=repeatable,
                negatable=item is bool and not repeatable,
                help=_field(info, "help"),
                prompt=_field(info, "prompt"),
                secret=is_secret_field(ann) or bool(_field(info, "secret")),
                convert=_field(info, "convert"),
                validate=_field(info, "validate"),
                complete=_field(info, "complete"),
                env=_field(info, "env"),
                declared="plain" if info is None else info.declared.name,
                variadic=variadic,
            ),
        )

    def problems(self) -> list[Problem]:
        """What stops this function from being a handler."""
        problems = list(self._problems)
        positionals = [slot.input for slot in self.slots if slot.input is not None and slot.input.positional]
        for index, param in enumerate(positionals):
            if param.variadic and index != len(positionals) - 1:
                after = ", ".join(other.name for other in positionals[index + 1 :])
                problems.append(self.problem(f"'{param.name}' takes every word left on the line, so nothing may follow it: {after} does"))
        return problems

    @property
    def inputs(self) -> tuple[Input, ...]:
        """Every input of the command, in the order they are declared."""
        return tuple(slot.input for slot in self.slots if slot.input is not None)

    @property
    def positionals(self) -> tuple[Input, ...]:
        """The inputs given by position, in the order they are declared."""
        return tuple(item for item in self.inputs if item.positional)

    @property
    def options(self) -> tuple[Input, ...]:
        """The inputs given as flags, in the order they are declared."""
        return tuple(item for item in self.inputs if not item.positional)

    @property
    def dependencies(self) -> tuple[Dependency, ...]:
        """Every dependency the handler asks for directly."""
        return tuple(slot.dependency for slot in self.slots if slot.dependency is not None)

    @property
    def takes_context(self) -> bool:
        """True when one parameter is annotated with the app's context class."""
        return any(slot.kind == "ctx" for slot in self.slots)

    def to_ir(self, *, base: Path | None = None, source: bool = False) -> dict[str, Any]:
        """The command as IR JSON: its inputs, its dependencies, its return, and where it is declared."""
        facts = self.facts
        return {
            "kind": self.kind,
            "name": self.name,
            "summary": self.summary,
            "description": self.description,
            "returns": self.returns.to_ir(),
            "mcp": self.mcp,
            "builtin": self.builtin,
            "context": self.takes_context,
            "params": [item.to_ir() for item in self.inputs],
            "depends": [item.to_ir(base=base) for item in self.dependencies],
            **(facts.to_ir(base=base, source=source) if facts is not None else {}),
            "problems": [problem.at((self.name,)).to_ir(base=base) for problem in self._problems],
        }

    def register(self, group: CommandGroup[Any]) -> None:
        """Declare this command under ``group``: as one of its commands, or as the command of the group itself."""
        declared = group.declarations
        if self.own and declared.own is not None:
            declared.problems.append(self.problem("two commands are registered for the group itself"))
            return
        if self.own:
            declared.own = self
            return
        if any(other.name == self.name for other in declared.commands):
            declared.problems.append(self.problem(f"command {self.name!r} is declared twice"))
        declared.commands.append(self)


def call_arguments(command: Command, values: Mapping[str, Any]) -> tuple[list[Any], dict[str, Any]]:
    """Split the resolved values into positional arguments and keyword arguments for the handler."""
    args: list[Any] = []
    kwargs: dict[str, Any] = {}
    for slot in command.slots:
        if slot.positional_only:
            args.append(values[slot.name])
        else:
            kwargs[slot.name] = values[slot.name]
    return args, kwargs
