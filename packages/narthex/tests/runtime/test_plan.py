"""The plan of an invocation: what ``plan: Plan`` is given, what a step does, and what a dry run emits.

The promises, each with a test: the annotation receives the same plan
``ctx.plan`` exposes; a step runs its body and returns its result in a real
run; a dry run records the text and never calls the body; ``plan.astep``
awaits an ``async def`` body the same way; and ``ctx.dry_run()`` opens the
same block as ``with plan:``. Run with::

    pytest
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest

from narthex import App, AppContext, Plan

if TYPE_CHECKING:
    from tests.support import Run


@pytest.fixture
def probe() -> tuple[App[Any], list[str]]:
    """An app whose commands take the plan, and the list its step bodies append to."""
    calls: list[str] = []
    app = App("probe")

    @app.cmd
    def who(plan: Plan, ctx: AppContext[Any]) -> dict[str, bool]:
        """The plan the annotation asked for, beside the one ``ctx`` exposes."""
        return {"same": plan is ctx.plan}

    @app.cmd
    def work(plan: Plan) -> dict[str, Any]:
        """A step whose body runs, and whose result the handler gets back."""

        def step(n: int) -> str:
            calls.append("step")
            return f"did {n}"

        n = 3
        with plan:
            return {"result": plan.step(f"do {n}", step, n)}

    @app.cmd
    async def wait(plan: Plan) -> dict[str, Any]:
        """An async step, awaited in a real run and only recorded in a dry one."""

        async def step() -> str:
            calls.append("async")
            return "done"

        with plan:
            return {"result": await plan.astep("wait for it", step)}

    @app.cmd
    def aliased(ctx: AppContext[Any]) -> dict[str, Any]:
        """The alias: ``ctx.dry_run()`` opens the same block ``with plan:`` does."""
        with ctx.dry_run() as plan:
            plan.step("only here", lambda: None)
        return {"same": plan is ctx.plan}

    return app, calls


class TestThePlanArrivesByAnnotation:
    """AC #1: the parameter and ``ctx.plan`` are one object."""

    def test_it_is_the_same_object_ctx_plan_exposes(self, probe: tuple[App[Any], list[str]], run: Run) -> None:
        app, _ = probe
        code, records, _, _ = run(app, "who")
        assert (code, records) == (0, [{"same": True}])


class TestAStep:
    """AC #3: the declaration is the execution moment."""

    def test_it_runs_its_body_and_returns_its_result(self, probe: tuple[App[Any], list[str]], run: Run) -> None:
        app, calls = probe
        code, records, _, _ = run(app, "work")
        assert (code, records) == (0, [{"result": "did 3"}])
        assert calls == ["step"]

    def test_a_dry_run_records_the_text_and_never_calls_the_body(self, probe: tuple[App[Any], list[str]], run: Run) -> None:
        app, calls = probe
        code, records, out, _ = run(app, "--dry-run", "work")
        assert (code, records) == (0, [{"dry_run": True, "steps": ["do 3"]}, {"result": None}])
        assert "would do 3" in out
        assert calls == []

    def test_an_async_step_is_awaited(self, probe: tuple[App[Any], list[str]], run: Run) -> None:
        app, calls = probe
        code, records, _, _ = run(app, "wait")
        assert (code, records) == (0, [{"result": "done"}])
        assert calls == ["async"]

    def test_a_dry_run_records_an_async_step_without_awaiting_its_body(self, probe: tuple[App[Any], list[str]], run: Run) -> None:
        app, calls = probe
        code, records, out, _ = run(app, "--dry-run", "wait")
        assert (code, records) == (0, [{"dry_run": True, "steps": ["wait for it"]}, {"result": None}])
        assert "would wait for it" in out
        assert calls == []


class TestTheDryRunAlias:
    """AC #2: ``with ctx.dry_run() as plan:`` still works, and is the same block."""

    def test_it_opens_the_same_block(self, probe: tuple[App[Any], list[str]], run: Run) -> None:
        app, _ = probe
        code, records, out, _ = run(app, "--dry-run", "aliased")
        assert (code, records) == (0, [{"dry_run": True, "steps": ["only here"]}, {"same": True}])
        assert "would only here" in out
