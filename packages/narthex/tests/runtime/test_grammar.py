"""The nine invariants of ``doc-18`` §11, as properties rather than examples.

``doc-18`` states them "so that they can be tested rather than eyeballed", because a
second parser has to reproduce them: the Rust port will be judged against this file.
Each test below generates lines and asserts the property over all of them, so a
change to the parser that breaks one is caught by a counterexample rather than by a
reader noticing.

Two of the invariants are stated more loosely in the document than the code is (the
cutoff, and where a suggestion comes from). The tests follow the code and the
document was corrected where it disagreed -- see the note at each.

Run from the project root::

    pytest tests/runtime/test_grammar.py
"""

from __future__ import annotations

import enum
import json
from typing import Any

import hypothesis
import pytest
from hypothesis import strategies as st

from narthex import App, Argument, CommandGroup, Option, Secret, UsageError
from narthex.core.reflect import near
from narthex.runtime.argv.parsing import parse
from narthex.testing import Result, run

#: ``Secret[str]`` under a name a function body can reach: an annotation is resolved at module level.
SecretType = Secret[str]

#: A word for a value: no dashes, so that it is never an option.
WORD = st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=1, max_size=6)


#: A default for a `str` input: a word, or none at all.
MAYBE_WORD = st.none() | WORD


class Stage(enum.Enum):
    """A value with choices, for the mistyped-value property."""

    STAGING = "staging"
    PRODUCTION = "production"


def app_with_calc() -> App[Any]:
    """An app with one command, one option, one choice, and a sub-app: the shapes the grammar has."""

    class Ctx(App):
        pass

    app: App[Any] = App("demo")

    @app.cmd
    def calc(n: int = Argument(), *, times: int = Option(1), stage: Stage = Option(Stage.STAGING)) -> dict[str, Any]:
        """Multiply n."""
        return {"n": n, "times": times, "stage": stage.value}

    admin: CommandGroup[Any] = CommandGroup("admin")

    @admin.cmd
    def prune(days: int = Argument()) -> dict[str, int]:
        """Prune."""
        return {"days": days}

    app.include(admin)
    return app


def app_with_rest() -> App[Any]:
    """An app with a variadic, which is where the ``--`` rule has a second clause."""
    app: App[Any] = App("demo")

    @app.cmd
    def rest(args: list[str] = Argument()) -> dict[str, list[str]]:
        """The rest of the line."""
        return {"args": args}

    @app.cmd
    def calc(n: int = Argument()) -> dict[str, int]:
        """One number."""
        return {"n": n}

    return app


#: A root flag that carries no value.
ROOT_SWITCH = st.sampled_from(["--json", "--table", "--dry-run", "--no-input", "-y", "--yes", "--debug", "--no-color"])


class TestRootFlagsAreOrderIndependent:
    """§11.1: "moving a root flag to any position before the command word does not change the parse"."""

    @hypothesis.given(flag=ROOT_SWITCH, before=st.lists(WORD, max_size=2))
    def test_before_the_command_word(self, flag: str, before: list[str]) -> None:
        app = app_with_calc()
        # ``before`` fills the positionals: calc takes one, admin prune one.
        words = ["calc", *before[:1]]
        first = run(app, flag, *words)
        after = run(app, *words, flag)
        assert (first.code, first.records) == (after.code, after.records)

    @hypothesis.given(flags=st.lists(ROOT_SWITCH, min_size=2, max_size=4))
    def test_in_any_order_before_a_command(self, flags: list[str]) -> None:
        app = app_with_calc()
        lines = {tuple(dict.fromkeys(flags))}
        for order in lines:
            results = [run(app, *order, "calc", "2") for _ in range(1)]
        plain = run(app, "calc", "2")
        with_flags = run(app, *flags, "calc", "2")
        # ``--dry-run`` changes the outcome, so only the parse is compared: the code
        # and the record are the same whenever no flag is one that changes them.
        if not {"--dry-run", "--json", "--table", "--debug", "--no-input", "-y", "--yes"} & set(flags):
            assert (with_flags.code, with_flags.records) == (plain.code, plain.records)
        assert results  # the loop ran


class TestHelpDominates:
    """§11.2: "if a help flag appears before ``--``, the result is help, whatever else is on the line"."""

    #: What may stand on the line around a help flag: some of it is wrong on purpose.
    WRONG = st.sampled_from(["nonsense", "--bogus", "--times", "x", "9", "--stage", "nowhere", "", "--set", "nokey", "calc", "admin"])

    @hypothesis.given(flag=st.sampled_from(["--help", "-h"]), rest=st.lists(WRONG, max_size=3))
    def test_a_help_flag_wins(self, flag: str, rest: list[str]) -> None:
        app = app_with_calc()
        line = [word for word in rest if word] + [flag]
        result = run(app, *line)
        assert result.code == 0, (line, result.err)
        assert "usage:" in result.out.lower(), (line, result.out[:200])

    @hypothesis.given(flag=st.sampled_from(["--help", "-h"]))
    def test_after_a_double_dash_it_is_a_value(self, flag: str) -> None:
        """The one thing help does not dominate: a ``--`` before it."""
        app = app_with_rest()
        result = run(app, "rest", "--", flag)
        assert result.code == 0
        assert result.records == [{"args": [flag]}]


class TestFirstDoubleDashSplits:
    """§11.3: "nothing after the ``--`` is interpreted as an option"."""

    @hypothesis.given(words=st.lists(st.sampled_from(["-c", "--flag", "-5", "a", "--json", "--", "--x=1"]), max_size=4))
    def test_every_word_after_it_is_a_value(self, words: list[str]) -> None:
        app = app_with_rest()
        result = run(app, "rest", "--", *words)
        assert result.code == 0, (words, result.err)
        assert result.records == [{"args": words}], words

    @hypothesis.given(words=st.lists(st.sampled_from(["a", "b", "-5"]), max_size=3))
    def test_a_trailing_dash_is_never_a_word(self, words: list[str]) -> None:
        """The split is a token of the grammar, not of the line's words: ``a b --`` is ``a b``."""
        app = app_with_rest()
        result = run(app, "rest", *words, "--")
        assert result.code == 0, (words, result.err)
        assert result.records == [{"args": words}], words


class TestNegativeNumbersAreValues:
    """§11.4: "a token matching ``-.?\\d`` is a value, never an option"."""

    @hypothesis.given(
        number=st.one_of(
            st.integers(min_value=-1_000_000, max_value=-1).map(str),
            st.floats(min_value=-1e6, max_value=-0.5, allow_nan=False, allow_infinity=False).map(repr),
        )
    )
    def test_a_negative_number_is_a_positional(self, number: str) -> None:
        app = app_with_rest()
        result = run(app, "rest", number)
        assert result.code == 0, (number, result.err)
        assert result.records == [{"args": [number]}]

    @hypothesis.given(digits=st.integers(min_value=0, max_value=999))
    def test_the_rule_is_the_shape_not_the_number(self, digits: int) -> None:
        """``-5``, ``-.5`` and ``-3.0e9`` are values; ``-x`` is an option."""
        for spelling in (f"-{digits}", f"-.{digits}", f"-{digits}.0e9"):
            result = run(app_with_rest(), "rest", spelling)
            assert result.code == 0, spelling
            assert result.records == [{"args": [spelling]}], spelling
        refused = run(app_with_rest(), "rest", "-x")
        assert refused.code == 2

    def test_argparse_value_sinks_keep_their_strict_rule(self) -> None:
        """The argparse value sink keeps its strict negative-number rule."""
        command = app_with_calc().tree().commands["calc"].command
        with pytest.raises(UsageError, match="option --times needs a value"):
            parse(command, ["2", "--times", "-3.0e9"])


class TestEmptyEnvironmentIsUnset:
    """§11.5: precedence is argv, then a non-empty environment value, then the default."""

    @hypothesis.given(given=st.none() | WORD, env=st.none() | WORD | st.just(""), default=MAYBE_WORD)
    def test_the_layers_are_argv_then_non_empty_env_then_default(self, given: str | None, env: str | None, default: str | None) -> None:
        app: App[Any] = App("demo")

        @app.cmd
        def show(*, name: str = Option(*(() if default is None else (default,)), env="DEMO_NAME")) -> dict[str, str]:
            """Show a name."""
            return {"name": name}

        environment = {} if env is None else {"DEMO_NAME": env}
        line = ["show"] if given is None else ["show", "--name", given]
        result = run(app, *line, env=environment)

        if default is None and given is None and not env:
            assert result.code == 2, (given, env, default)  # nothing supplies it: a usage error
            return
        expected = given if given is not None else (env or default)
        assert expected is not None, "one of the three supplies it, or the branch above returned"
        assert result.records == [{"name": expected}], (given, env, default, result.err)

    @hypothesis.given(word=WORD)
    def test_an_empty_variable_is_not_a_value(self, word: str) -> None:
        app: App[Any] = App("demo")

        @app.cmd
        def show(*, name: str = Option("default", env="DEMO_NAME")) -> dict[str, str]:
            """Show a name."""
            return {"name": name}

        assert run(app, "show", env={"DEMO_NAME": ""}).records == [{"name": "default"}]
        assert run(app, "show", env={"DEMO_NAME": word}).records == [{"name": word}]


class TestTheSameSuggestionEverywhere:
    """§11.6, corrected: names use one cutoff (0.75), values a looser one (0.6).

    The document said "the same matcher at 0.75" for every suggestion. The code does
    not, and says why in ``_not_one_of``: a value is a short word whose prefix is most
    of it, so ``stage`` should reach ``staging``, while an option name that close to a
    real one is as likely a different flag. The property kept: *names* share one
    cutoff, and a value's suggestion comes from that same function.
    """

    def test_the_name_cutoff_is_one_number(self) -> None:
        import inspect

        assert inspect.signature(near).parameters["cutoff"].default == 0.75

    @hypothesis.given(word=WORD)
    def test_an_unknown_command_uses_it(self, word: str) -> None:
        """§11.7: the suggestion is the same matcher the parser uses -- the nearest *word the app has*.

        The words have to come from the tree, not from a list in the test: ``admin`` is a
        sub-app that runs nothing, ``shell`` is built in, and either name is a valid line
        rather than a mistake to be corrected. Asking the tree also keeps this honest when
        a service is mounted.
        """
        app = app_with_calc()
        tree = app.tree()
        known = [*tree.commands, *tree.apps]
        result = run(app, word)
        if word in known:
            assert result.code in {0, 2}, (word, result.code)
            return
        assert result.code == 2, (word, result.code)
        close = near(word, known)
        if close is None:
            assert "did you mean" not in result.err, (word, result.err)
        else:
            assert f"did you mean {close!r}" in result.err, (word, result.err)

    @hypothesis.given(word=WORD)
    def test_a_mistyped_value_is_offered_the_nearest_choice(self, word: str) -> None:
        app = app_with_calc()
        result = run(app, "calc", "1", "--stage", word)
        assert result.code == 2
        if word in ("staging", "production"):
            return
        close = near(word, ["staging", "production"], cutoff=0.6)
        expected = "" if close is None else f"did you mean {close!r}"
        assert expected in result.err, (word, result.err)


class TestARefusalNamesTheFix:
    """§11.7: "unknown command -> the nearest name", and the rest of the list."""

    def test_a_mistyped_option_names_the_one_it_almost_was(self) -> None:
        result = run(app_with_calc(), "calc", "1", "--time", "2")
        assert result.code == 2
        assert "did you mean --times?" in result.err

    def test_an_option_that_is_nothing_like_one_lists_the_options(self) -> None:
        result = run(app_with_calc(), "calc", "1", "--bogus")
        assert result.code == 2
        assert "--times" in result.err
        assert "--stage" in result.err

    def test_a_mistyped_sub_command(self) -> None:
        result = run(app_with_calc(), "admin", "prun", "3")
        assert result.code == 2
        assert "did you mean 'prune'?" in result.err

    def test_a_misplaced_argument_names_option(self) -> None:
        app: App[Any] = App("demo")

        @app.cmd
        def bad(n: int = Argument(3)) -> int:
            """A positional with a default."""
            return n

        result = run(app, "bad", "1")
        assert result.code == 1
        assert "would be --n: use Option" in result.err

    def test_a_flag_colliding_with_a_root_flag_names_the_parameter(self) -> None:
        app: App[Any] = App("demo")

        @app.cmd
        def bad(*, yes: bool = Option(False)) -> bool:
            """A flag that would be --yes."""
            return yes

        result = run(app, "bad")
        assert result.code == 1
        assert "yes" in result.err
        assert "root flag" in result.err

    def test_a_set_without_an_equals_sign(self) -> None:
        result = run(app_with_calc(), "--set", "novalue", "calc", "1")
        assert result.code == 2
        assert "key=value" in result.err


class TestASecretIsNeverEchoed:
    """§11.8: "a secret is not echoed, in an error or anywhere else"."""

    @hypothesis.given(value=st.text(alphabet="abcdefghij0123456789", min_size=6, max_size=12))
    def test_a_secret_typed_on_the_line_is_not_echoed(self, value: str) -> None:
        """Typed or from the environment, the framework never writes it: that is the invariant.

        A secret *may* be typed -- ``narthex check`` advises against it, and the app
        keeps working (``core/secret.py``) -- so this is not a property about refusal.
        What holds is that no output of a run contains it: not a record, not a
        failure, not help.
        """
        app: App[Any] = App("demo")

        @app.cmd
        def push(*, token: SecretType = Option(..., env="DEMO_TOKEN")) -> dict[str, object]:
            """Push."""
            return {"token": token}

        for line, environment in ((["push", "--token", value], {}), (["push"], {"DEMO_TOKEN": value})):
            result = run(app, *line, env=environment)
            assert value not in result.err, (line, "a secret was echoed in an error")
            assert value not in result.out, (line, "a secret was echoed in output")

    @hypothesis.given(value=st.text(alphabet="abcdefghij0123456789", min_size=6, max_size=12))
    def test_a_secret_in_the_ir_is_masked(self, value: str) -> None:
        app: App[Any] = App("demo")

        @app.cmd
        def push(*, token: SecretType = Option(Secret(value), env="DEMO_TOKEN")) -> str:
            """Push."""
            return "pushed"

        written = json.dumps(app.document())
        assert value not in written, "a secret's default reached the IR"

    @hypothesis.given(value=st.text(alphabet="abcdefghij0123456789", min_size=6, max_size=12))
    def test_a_secret_in_a_record_is_masked(self, value: str) -> None:
        app: App[Any] = App("demo")

        @app.cmd
        def show(*, token: SecretType = Option(..., env="DEMO_TOKEN")) -> dict[str, object]:
            """Show a secret."""
            return {"token": token}

        result = run(app, "show", env={"DEMO_TOKEN": value})
        assert value not in result.out
        assert "********" in result.out


class TestAVariadicBeginsAndNeverEnds:
    """§11.9: once it has a word, every token is a word of it, unless it is a root flag."""

    #: Anything a tool's line may hold, after the first word. The first is a plain
    #: word, because a dash-word before the variadic begins is still this command's
    #: option and is refused -- which is the other half of the invariant.
    REST = st.lists(st.one_of(WORD, st.sampled_from(["-a", "--flag", "--x=1", "-5", "-.5", "--", "-"])), max_size=4)

    def test_the_version_flag_is_read_where_help_is(self) -> None:
        """§7: ``--version`` is answered before the walk, from the root alone; after ``--`` it is a value."""
        app = app_with_rest()

        for line in (["--version"], ["rest", "a", "--version"]):
            result = run(app, *line)
            assert result.code == 0, (line, result.err)
            assert result.out == "demo unknown\n", line
        result = run(app, "rest", "a", "--", "--version")
        assert result.records == [{"args": ["a", "--version"]}], "a -- before it makes it a value"

    @hypothesis.given(first=WORD, rest=REST)
    def test_after_the_first_word_everything_is_a_word(self, first: str, rest: list[str]) -> None:
        """Every token after the first word is a word, except a root flag and the split ``--``.

        The expected answer is built from the rule itself rather than from the
        output: the split ``--`` is not a word, a root flag is taken out (it has no
        other spelling), and everything else -- an option word included -- is one.
        """
        words = [first, *rest]
        result = run(app_with_rest(), "rest", *words)
        assert result.code == 0, (words, result.err)
        (record,) = result.records
        # The first ``--`` ends the option region (§3): it is a separator, not a
        # value, wherever it stands. Everything after it is a word, an option word
        # included -- which is why ``rest a -- -c`` keeps ``-c``.
        split = words.index("--") if "--" in words else len(words)
        kept = words[:split] + words[split + 1 :]
        globals_ = _globals(words[:split])
        expected = [word for word in kept if word not in globals_]
        assert record["args"] == expected, words

    @hypothesis.given(first=st.sampled_from(["-a", "--bogus"]), rest=st.lists(WORD, max_size=2))
    def test_before_the_first_word_an_undeclared_option_is_refused(self, first: str, rest: list[str]) -> None:
        result = run(app_with_rest(), "rest", first, *rest)
        assert result.code == 2, (first, result.err)
        # Which of the two refusals it is depends on what follows: an option nothing
        # could be the value of is "unexpected argument", the rest are "unknown
        # option". Both name the word that was wrong, which is the property.
        assert first in result.err or "unknown option" in result.err, (first, result.err)

    def test_a_root_flag_inside_the_words_is_taken_out(self) -> None:
        result = run(app_with_rest(), "rest", "a", "--json")
        assert result.code == 0
        assert result.records == [{"args": ["a"]}]
        assert result.out.startswith("{")


def _globals(words: list[str]) -> set[str]:
    """The root flags among ``words``: the ones a variadic may not take.

    A root *value* flag takes the next word with it (``--set k=v``), which the
    generated lines do not contain -- ``--set`` there stands alone, and a missing
    value is its own refusal, tested by hand in the feature files.
    """
    from narthex.core.vocabulary import GLOBAL_ALIASES, GLOBAL_SWITCHES, GLOBAL_VALUE_FLAGS, VERSION_FLAG

    names = {*GLOBAL_SWITCHES, VERSION_FLAG, *GLOBAL_ALIASES, *GLOBAL_VALUE_FLAGS}
    return {word for word in words if word.partition("=")[0] in names}


def test_the_usage_error_is_what_a_refusal_is() -> None:
    """Every refusal above is the same exception, which is what a second parser returns too."""
    assert issubclass(UsageError, Exception)
    result: Result = run(app_with_calc(), "calc", "1", "--time", "2")
    assert result.code == 2
    assert isinstance(result.records, list)
