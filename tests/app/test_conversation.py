"""How the game reads in the conversation (specs/page.md, "The conversation", "The secret")."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any

from wica import CommandExecution, Event, WorldEntry
from wica.agent import CommandIssued
from wica.world import WorldEntryVersion
from wica_interaction.capabilities.hearing import SPEECH_INPUT
from wica_interaction.capabilities.page import TYPED_INPUT

from pictionagent.app.conversation import (
    HIDDEN,
    LastLines,
    LinesView,
    display_entry,
    mask_secret,
    with_labels,
)
from pictionagent.capabilities.game import world as w


def entry(key: str, value: Any) -> WorldEntry:
    return WorldEntry(
        key=key,
        type=object,
        bypass_coalescing=False,
        current=WorldEntryVersion(id=1, value=value, timestamp=datetime.now(UTC)),
        previous=None,
    )


def execution(
    name: str, args: dict[str, Any], state: Any = "running", result: str | None = None
):
    return entry(
        f"agent:command:{name}-1",
        CommandExecution(name=name, args=args, state=state, result=result),
    )


def test_draw_item_never_shows_its_argument() -> None:
    for state in ("running", "complete"):
        shown = display_entry(execution("draw_item", {"item": "giraffe"}, state))

        assert shown is not None
        assert "giraffe" not in shown.label
        assert "giraffe" not in (shown.detail or "")
        assert HIDDEN in (shown.detail or "")


def test_the_voice_shows_what_was_said() -> None:
    shown = display_entry(execution("say", {"text": "Ready? Let's go!"}))

    assert shown is not None
    assert shown.label == "🗣️ say"
    assert shown.detail == "Ready? Let's go!"


def test_other_commands_are_left_to_the_default() -> None:
    assert display_entry(execution("stop_drawing", {})) is None
    assert display_entry(entry(w.GAME_PHASE, w.GamePhase.IDLE)) is None


def test_a_capabilitys_label_comes_first() -> None:
    display = with_labels({"people_in_view": lambda value: f"👀 {value}"})

    shown = display(entry("people_in_view", "person 1"))
    fallback = display(execution("draw_item", {"item": "giraffe"}))

    assert shown is not None and shown.label == "👀 person 1"
    assert fallback is not None and HIDDEN in (fallback.detail or "")


class FakeWica:
    """The two instrumentation events ``mask_secret`` subscribes to."""

    def __init__(self) -> None:
        self.on_agent_command_started: Event[CommandIssued] = Event()
        self.on_agent_command: Event[CommandIssued] = Event()


def test_the_events_mask_the_argument_for_later_subscribers() -> None:
    wica = FakeWica()
    mask_secret(wica)  # type: ignore[arg-type]
    seen: list[dict[str, Any]] = []
    wica.on_agent_command_started.subscribe(
        lambda command: seen.append(dict(command.args))
    )
    wica.on_agent_command.subscribe(lambda command: seen.append(dict(command.args)))

    wica.on_agent_command_started.emit(
        CommandIssued("draw_item", {"item": "giraffe"}, "1")
    )
    wica.on_agent_command.emit(CommandIssued("draw_item", {"item": "giraffe"}, "1"))
    wica.on_agent_command.emit(
        CommandIssued("set_category", {"category": "Animals"}, "2")
    )

    assert seen == [{"item": HIDDEN}, {"item": HIDDEN}, {"category": "Animals"}]


class ListenedWorld:
    """The World calls ``LastLines`` makes: whether a key is registered, and its listener, kept to
    be called by the test. *registered* are the keys it holds."""

    def __init__(self, registered: tuple[str, ...]) -> None:
        self.listeners: dict[str, Any] = {}
        self._registered = registered

    def is_registered(self, key: str) -> bool:
        return key in self._registered

    def add_listener(self, key: str, listener: Any) -> None:
        self.listeners[key] = listener


def test_the_last_lines_are_each_sides_last_words() -> None:
    wica = FakeWica()
    world = ListenedWorld((SPEECH_INPUT, TYPED_INPUT))
    wica.world = world  # type: ignore[attr-defined]
    lines = LastLines(wica)  # type: ignore[arg-type]
    assert lines.snapshot() == LinesView()

    def utter(text: str | None, key: str = SPEECH_INPUT) -> None:
        asyncio.run(world.listeners[key](entry(key, text)))

    utter("is it a cat?")
    wica.on_agent_command.emit(
        CommandIssued("say", {"text": " Not quite! "}, "1", is_output=True)
    )
    # A tool Command, an empty segment and an expired utterance change nothing.
    wica.on_agent_command.emit(CommandIssued("say", {"text": "tool"}, "2"))
    utter("")
    utter(None)

    assert lines.snapshot() == LinesView(player="is it a cat?", host="Not quite!")


def test_a_typed_line_is_the_players_last_line_too() -> None:
    wica = FakeWica()
    world = ListenedWorld((TYPED_INPUT,))  # no `hearing`: typed lines only
    wica.world = world  # type: ignore[attr-defined]
    lines = LastLines(wica)  # type: ignore[arg-type]

    asyncio.run(world.listeners[TYPED_INPUT](entry(TYPED_INPUT, "a giraffe?")))

    assert SPEECH_INPUT not in world.listeners
    assert lines.snapshot().player == "a giraffe?"
