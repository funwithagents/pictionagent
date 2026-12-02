"""How the game reads in the conversation (specs/page.md, "The conversation", "The secret")."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any

from wica import CommandExecution, Event, WorldEntry
from wica.agent import CommandIssued
from wica.world import WorldEntryVersion

from pictionagent import world as w
from pictionagent.conversation import (
    HIDDEN,
    LastLines,
    LinesView,
    display_entry,
    mask_secret,
    with_body_labels,
)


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


def test_prepare_drawing_never_shows_its_argument() -> None:
    for state in ("running", "complete"):
        shown = display_entry(execution("prepare_drawing", {"item": "giraffe"}, state))

        assert shown is not None
        assert "giraffe" not in shown.label
        assert "giraffe" not in (shown.detail or "")
        assert HIDDEN in (shown.detail or "")


def test_the_voice_shows_what_was_said() -> None:
    shown = display_entry(execution("say", {"text": "Ready? Let's go!"}))

    assert shown is not None
    assert shown.label == "🗣️ say"
    assert shown.detail == "Ready? Let's go!"


def test_the_player_utterance_is_the_players_side() -> None:
    shown = display_entry(entry(w.PLAYER_UTTERANCE, "is it a cat?"))

    assert shown is not None
    assert shown.label == '🗣️ "is it a cat?"'


def test_other_commands_are_left_to_the_default() -> None:
    assert display_entry(execution("stop_drawing", {})) is None
    assert display_entry(entry(w.GAME_PHASE, w.GamePhase.IDLE)) is None


def test_a_body_label_comes_first() -> None:
    display = with_body_labels({"users_in_view": lambda value: f"👀 {value}"})

    shown = display(entry("users_in_view", "user 1"))
    fallback = display(execution("prepare_drawing", {"item": "giraffe"}))

    assert shown is not None and shown.label == "👀 user 1"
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
        CommandIssued("prepare_drawing", {"item": "giraffe"}, "1")
    )
    wica.on_agent_command.emit(
        CommandIssued("prepare_drawing", {"item": "giraffe"}, "1")
    )
    wica.on_agent_command.emit(
        CommandIssued("set_category", {"category": "Animals"}, "2")
    )

    assert seen == [{"item": HIDDEN}, {"item": HIDDEN}, {"category": "Animals"}]


class ListenedWorld:
    """The one World call ``LastLines`` makes: its listener, kept to be called by the test."""

    def __init__(self) -> None:
        self.listeners: dict[str, Any] = {}

    def add_listener(self, key: str, listener: Any) -> None:
        self.listeners[key] = listener


def test_the_last_lines_are_each_sides_last_words() -> None:
    wica = FakeWica()
    world = ListenedWorld()
    wica.world = world  # type: ignore[attr-defined]
    lines = LastLines(wica)  # type: ignore[arg-type]
    assert lines.snapshot() == LinesView()

    def utter(text: str | None) -> None:
        asyncio.run(
            world.listeners[w.PLAYER_UTTERANCE](entry(w.PLAYER_UTTERANCE, text))
        )

    utter("is it a cat?")
    wica.on_agent_command.emit(
        CommandIssued("say", {"text": " Not quite! "}, "1", is_output=True)
    )
    # A tool Command, an empty segment and an expired utterance change nothing.
    wica.on_agent_command.emit(CommandIssued("say", {"text": "tool"}, "2"))
    utter("")
    utter(None)

    assert lines.snapshot() == LinesView(player="is it a cat?", host="Not quite!")
