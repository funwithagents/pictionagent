"""A fake host for whole rounds over the controller: WICA's scripted model, made to react.

WICA's fake model replays a fixed script, one step per reasoning call. How many calls a round takes
depends on how wakes coalesce, so a fixed script drifts. This host instead decides each step from
the game's state when it is called — one move at a time, as the game rules teach — so a round plays
the same way whatever the timing. It is installed in place of WICA's model builder for the
``fake`` provider, for one test.
"""

from __future__ import annotations

from typing import Any

import pytest
import wica.agent
from wica import CommandExecution, World
from wica.fake_model import FakeChatModel
from wica_interaction.capabilities.hearing import SPEECH_INPUT
from wica_interaction.capabilities.page import TYPED_INPUT

from pictionagent.capabilities.game import world as w
from pictionagent.capabilities.game.world import DrawingStatus, GraceStatus

# Commands that run while the round goes on; any other one running means "wait for it".
_LONG_RUNNING = {"draw_item", "start_grace_period", "say"}


class Host:
    """The host's decisions: which item to draw, and how long the grace period lasts."""

    def __init__(self, *, item: str = "giraffe", grace_seconds: int = 1) -> None:
        self.item = item
        self.grace_seconds = grace_seconds
        self.world: World | None = None
        self.moves: list[str] = []

    def _busy(self, world: World) -> bool:
        keys = world.keys()  # a list: the World is not a mapping
        for key in keys:
            value = world.get(key) if key.startswith("agent:command:") else None
            if (
                isinstance(value, CommandExecution)
                and value.state == "running"
                and value.name not in _LONG_RUNNING
            ):
                return True
        return False

    def decide(self) -> dict[str, Any]:
        world = self.world
        if world is None or self._busy(world):
            return {"text": ""}
        step = self._decide(world)
        for call in step.get("tool_calls", []):
            self.moves.append(call["name"])
        return step

    def _decide(self, world: World) -> dict[str, Any]:
        heard = _heard(world).lower()
        category = world.get(w.SELECTED_CATEGORY)
        item = world.get(w.SECRET_ITEM)
        drawing = world.get(w.DRAWING_STATUS)
        grace = world.get(w.GRACE_STATUS)
        outcome = world.get(w.ROUND_OUTCOME)
        right = self.item in heard

        if outcome is not None:
            if "again" in heard:
                return call("start_round")
            return {"text": ""}
        if "stop" in heard and (category is not None or item is not None):
            return call("end_round", outcome="cancelled", say="Here is what it was!")
        if category is None:
            if heard:
                return call("set_category", category="Animals", say="Animals it is!")
            return {"text": ""}
        if drawing is None:
            return call("draw_item", item=self.item, say="Got one, here it comes!")
        if drawing is DrawingStatus.GENERATING:
            return {"text": ""}
        if drawing is DrawingStatus.RUNNING:
            if right:
                return call("stop_drawing", say="Yes, you got it!")
            if heard:
                return {"text": "<say>Not quite, keep guessing!</say>"}
            return {"text": ""}
        if drawing is DrawingStatus.STOPPED and grace is None:
            return call("end_round", outcome="guessed")
        if grace is None:
            if right:
                return call("end_round", outcome="guessed")
            return call("start_grace_period", seconds=self.grace_seconds)
        if grace is GraceStatus.RUNNING:
            if right:
                return call("stop_grace_period")
            return {"text": ""}
        if grace is GraceStatus.CANCELLED:
            return call("end_round", outcome="guessed")
        return call("end_round", outcome="revealed", say="Time is up!")


def _heard(world: World) -> str:
    """What a player just said or typed: `hearing`'s `speech_input`, else the page's
    `typed_input`, whichever is registered and holds a line."""
    for key in (SPEECH_INPUT, TYPED_INPUT):
        if world.is_registered(key):
            value = world.get(key)
            if value:
                return str(value)
    return ""


def call(name: str, *, say: str | None = None, **args: Any) -> dict[str, Any]:
    step: dict[str, Any] = {"tool_calls": [{"name": name, "args": args}]}
    if say is not None:
        step["text"] = f"<say>{say}</say>"
    return step


class HostModel(FakeChatModel):
    """WICA's fake model, with each step decided by a ``Host`` instead of read from a script."""

    host: Any = None

    def _next_step(self) -> tuple[dict[str, Any], int]:
        index = self._cursor
        self._cursor += 1
        return self.host.decide(), index


def install(monkeypatch: pytest.MonkeyPatch, host: Host) -> list[HostModel]:
    """Make every ``fake``-provider agent built from now on play *host*; returns the models built."""
    built: list[HostModel] = []
    original = wica.agent.build_chat_model

    def build(config: Any, *, secrets: Any = None) -> Any:
        if config.provider != "fake":
            return original(config, secrets=secrets)
        model = HostModel(host=host, delay_s=0)
        built.append(model)
        return model

    monkeypatch.setattr(wica.agent, "build_chat_model", build)
    return built
