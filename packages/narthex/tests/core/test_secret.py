"""``Secret``: a value read once, and redacted everywhere it could be printed.

A secret is declared in a type, not in a flag: ``token: Secret[str]``. The tests
below are the promises — the only read is ``expose()``, and every surface that
prints a value prints the mask instead.

Run with::

    pytest
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any, cast

import pytest

from narthex import App, Secret
from narthex.core.secret import MASK, redacted, secret_of

if TYPE_CHECKING:
    from tests.support import Run

CANARY = "s3cret-canary"


def _inputs(document: object) -> list[dict[str, Any]]:
    """Every input descriptor in an IR document, wherever the tree puts it: a shape whose ``kind`` is ``input``."""
    if isinstance(document, dict):
        mapping = cast("dict[str, object]", document)
        this = [mapping] if mapping.get("kind") == "input" else []
        return this + [found for value in mapping.values() for found in _inputs(value)]
    if isinstance(document, list):
        return [found for item in cast("list[object]", document) for found in _inputs(item)]
    return []


def an_app() -> App[Any]:
    """An app whose one command takes a secret, returns it in a record, and prints it."""
    app: App[Any] = App("demo")

    @app.cmd
    def deploy(token: Secret[str], region: str = "eu") -> dict[str, Any]:
        """Deploy with a token."""
        return {"token": token, "region": region, "exposed": token.expose()}

    return app


class TestTheType:
    """What the value itself says about itself."""

    def test_repr_str_and_format_are_the_mask(self) -> None:
        token = Secret(CANARY)
        assert CANARY not in repr(token)
        assert str(token) == MASK
        assert f"{token}" == MASK
        assert f"{token:>12}" == MASK
        assert CANARY not in "".join([repr(token), str(token), f"{token}"])

    def test_expose_is_the_only_read(self) -> None:
        assert Secret(CANARY).expose() == CANARY

    def test_two_secrets_are_equal_when_their_values_are(self) -> None:
        assert Secret(CANARY) == Secret(CANARY)
        assert Secret(CANARY) != Secret("other")

    def test_a_secret_is_hashable(self) -> None:
        assert len({Secret(CANARY), Secret(CANARY)}) == 1

    def test_the_mask_of_a_settings_field_is_the_same_string(self) -> None:
        from narthex.settings import MASK as SETTINGS_MASK

        assert MASK == SETTINGS_MASK


class TestTheAnnotation:
    """What the framework reads off an annotation."""

    @pytest.mark.parametrize(
        "ann",
        [Secret[str], Secret[int], Secret],
    )
    def test_a_secret_annotation_is_recognised(self, ann: Any) -> None:
        assert secret_of(ann) is not None

    def test_the_wrapped_type_is_what_the_token_is_converted_to(self) -> None:
        assert secret_of(Secret[str]) is str
        assert secret_of(Secret[int]) is int
        assert secret_of(Secret) is Secret

    @pytest.mark.parametrize("ann", [str, int, list[str], None])
    def test_anything_else_is_not_a_secret(self, ann: Any) -> None:
        assert secret_of(ann) is None


class TestInAnApp:
    """What a command that declares a secret sees, and what a user can read."""

    def test_the_token_arrives_converted_to_what_the_secret_wraps(self, run: Run) -> None:
        app: App[Any] = App("demo")

        @app.cmd
        def port(token: Secret[int]) -> dict[str, Any]:
            """Take a port as a secret."""
            return {"port": token.expose(), "kind": type(token.expose()).__name__}

        _, _, out, _ = run(app, "--json", "port", "8080")
        assert json.loads(out)["port"] == 8080

    def test_a_token_that_does_not_convert_is_a_usage_error(self, run: Run) -> None:
        app: App[Any] = App("demo")

        @app.cmd
        def port(token: Secret[int]) -> None:
            """Take a port as a secret."""

        code, _, _, err = run(app, "port", "eighty")
        assert code == 2
        assert "token" in err  # the refusal names the input, not the type the secret wraps

    def test_a_secret_returned_in_a_record_is_redacted(self, run: Run) -> None:
        code, _, out, err = run(an_app(), "--json", "deploy", CANARY)
        assert code == 0
        assert err == ""
        assert json.loads(out)["token"] == MASK
        assert json.loads(out)["exposed"] == CANARY  # the command read it, on purpose

    def test_a_token_in_the_wrong_place_is_not_echoed(self, run: Run) -> None:
        app: App[Any] = App("demo")

        @app.cmd
        def deploy(token: Secret[str] = Secret(CANARY)) -> None:
            """Deploy."""

        for argv in (("deploy", CANARY), ("--json", "deploy", CANARY)):
            code, _, out, err = run(app, *argv)
            assert code == 2
            assert CANARY not in out + err

    def test_a_secret_in_the_text_view_is_redacted(self, run: Run) -> None:
        _, _, out, _ = run(an_app(), "deploy", CANARY)
        first = out.partition("exposed")[0]
        assert CANARY not in first  # the record's own field is the mask; only ``exposed`` reads it
        assert MASK in first

    def test_a_secret_returned_under_ndjson_is_redacted(self, run: Run) -> None:
        _, _, out, _ = run(an_app(), "--json", "deploy", CANARY)
        assert CANARY not in out.split("exposed")[0]
        assert json.loads(out)["token"] == MASK

    def test_the_help_of_a_command_marks_its_secret(self, run: Run) -> None:
        _, _, out, _ = run(an_app(), "deploy", "--help")
        assert "TOKEN" in out
        assert CANARY not in out

    def test_the_ir_marks_the_input_secret(self) -> None:
        from narthex.core import serialize

        document = serialize.tree(an_app())
        text = json.dumps(document)
        assert CANARY not in text
        inputs = [item for item in _inputs(document) if item.get("name") == "token"]
        assert inputs
        assert inputs[0]["secret"] is True

    def test_a_secret_default_is_redacted_in_the_ir(self) -> None:
        from narthex.core import serialize

        app: App[Any] = App("demo")

        @app.cmd
        def deploy(token: Secret[str] = Secret(CANARY)) -> None:
            """Deploy with a token that has a default."""

        text = json.dumps(serialize.tree(app))
        assert CANARY not in text
        assert MASK in text

    def test_a_secret_default_is_redacted_in_help(self, run: Run) -> None:
        app: App[Any] = App("demo")

        @app.cmd
        def deploy(token: Secret[str] = Secret(CANARY)) -> None:
            """Deploy with a token that has a default."""

        _, _, out, _ = run(app, "deploy", "--help")
        assert CANARY not in out


class TestRedaction:
    """``redacted`` reaches inside what a value holds."""

    def test_a_secret_in_a_mapping_is_redacted(self) -> None:
        assert redacted({"token": Secret(CANARY), "region": "eu"}) == {"token": MASK, "region": "eu"}

    def test_a_secret_in_a_sequence_is_redacted(self) -> None:
        assert redacted([Secret(CANARY), "eu"]) == [MASK, "eu"]

    def test_a_plain_value_is_left_alone(self) -> None:
        assert redacted("eu") == "eu"
        assert redacted(None) is None
