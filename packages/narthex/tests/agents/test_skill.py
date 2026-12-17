"""The skill document: what an agent reads about an app."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pytest_bdd import given, parsers, scenarios, then

from narthex import Agent, App
from tests.agents.support import declare
from tests.support import Result, says

if TYPE_CHECKING:
    from pathlib import Path

scenarios("agents/skill.feature")

TEMPLATE = """\
{% extends "narthex/agents/templates/Skill.md.j2" %}
{% block commands %}
{% for command in commands %}- {{ command.path | backtick }}: {{ command.summary }}
{% endfor %}

{% endblock %}
"""
"""A template of an app's own: the built-in document, with its commands written as one list of tools."""


@given(parsers.parse('the app "{name}" with a skill template of its own'), target_fixture="app")
def the_app_with_a_skill_template_of_its_own(tmp_path: Path, name: str) -> App[Any]:
    templates = tmp_path / "templates"
    (templates / "agents" / "templates").mkdir(parents=True)
    (templates / "agents" / "templates" / "Skill.md.j2").write_text(TEMPLATE, encoding="utf-8")
    app: App[Any] = App(name, help="A demo app.", agent=Agent(), templates=templates)
    declare(app, [["greet"], ["invoice total"]])
    return app


def test_the_old_skill_template_path_is_not_an_override(tmp_path: Path) -> None:
    templates = tmp_path / "templates"
    (templates / "agents").mkdir(parents=True)
    (templates / "agents" / "skill.md.j2").write_text("# Custom {{ name }}\n", encoding="utf-8")
    agent = Agent()
    app: App[Any] = App("demo", help="A demo app.", agent=agent, templates=templates)
    document = agent.skill(app)
    assert "# Custom demo" not in document
    assert "# demo" in document


@then(parsers.parse('the output does not say "{text}"'))
def the_output_does_not_say(result: Result, text: str) -> None:
    assert not says(result.out, text)
