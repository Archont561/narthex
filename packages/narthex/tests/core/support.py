"""What the tests of the core share: the settings models, and the app the built-in ``config`` commands are mounted on."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from narthex import App, AppContext, Field, Settings


class Mode(StrEnum):
    dev = "dev"
    prod = "prod"


@dataclass
class Model:
    """The settings of the throwaway apps below."""

    url: str = Field("https://example.test", help="Base URL")
    token: str = Field("", secret=True, help="API token")
    retries: int = Field(3, help="How often a request is retried")
    tags: list[str] = Field(default_factory=list, help="Tags")
    mode: Mode = Field(Mode.dev, help="Which backend")


class Ctx(AppContext[Any]):
    """The context of the throwaway apps below."""


@dataclass
class Other:
    """A second settings model, to stand in for the first one."""

    only: str = "other"


@dataclass
class Required:
    """A model with a setting that has no default."""

    name: str = Field(help="Who to greet")


app: App[Any] = App("demo", settings=Settings(Model))
