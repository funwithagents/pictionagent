"""How the game reads in the conversation (specs/page.md, "The conversation", "The secret").

The conversation is WICA's own transcript. This module gives it two things:

- ``display_entry``, the display hook WICA's transcript accepts: the host's spoken or written lines
  titled as such, and ``draw_item`` with its argument hidden; ``with_labels`` tries the
  capabilities' own labels first (what the players said or typed, the robot's people);
- ``mask_secret``, which hides ``draw_item``'s argument in the instrumentation events themselves.
  WICA hands each subscriber of an event the same copy of the arguments and lets a subscriber
  change it without touching what the Command receives; subscribed before the transcript, it masks
  the argument before the transcript first draws the item. The display hook alone would leave the
  raw argument on screen from the Command's start until its first state change.

And for the Game tab's subtitles, ``LastLines``: the last line each side said.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from wica import CommandExecution, Wica, WorldEntry
from wica.agent import CommandIssued
from wica.contrib.gradio import EntryDisplay
from wica_interaction.capabilities.hearing import SPEECH_INPUT
from wica_interaction.capabilities.page import TYPED_INPUT

HIDDEN = "«hidden»"
SECRET_COMMAND = "draw_item"
SECRET_ARGUMENT = "item"
# The name of every voice the host speaks or writes through (the embodiments' and the text voice).
VOICE_COMMAND = "say"


def _masked(args: Mapping[str, Any]) -> dict[str, Any]:
    return {k: (HIDDEN if k == SECRET_ARGUMENT else v) for k, v in args.items()}


def display_entry(entry: WorldEntry) -> EntryDisplay | None:
    """How a game entry reads in the conversation; ``None`` leaves it to WICA's default."""
    value = entry.current.value
    if isinstance(value, CommandExecution):
        if value.name == SECRET_COMMAND:
            args = ", ".join(f"{k}={v!r}" for k, v in _masked(value.args).items())
            return EntryDisplay(f"🦾 {SECRET_COMMAND}", f"{SECRET_COMMAND}({args})")
        if value.name == VOICE_COMMAND:
            return EntryDisplay(f"🗣️ {VOICE_COMMAND}", str(value.args.get("text", "")))
    return None


def with_labels(
    labels: Mapping[str, Callable[[Any], str]],
) -> Callable[[WorldEntry], EntryDisplay | None]:
    """The hook, with the capabilities' own labels for their entries tried first: the session's
    ``entry_labels`` (``hearing``'s, the page's, the robot's people)."""

    def display(entry: WorldEntry) -> EntryDisplay | None:
        label = labels.get(entry.key)
        value = entry.current.value
        if label is not None and value is not None:
            return EntryDisplay(label(value))
        return display_entry(entry)

    return display


def mask_secret(wica: Wica) -> None:
    """Hide ``draw_item``'s argument in the events every later subscriber receives. Call it before
    building the transcript."""

    def mask(command: CommandIssued) -> None:
        if command.name == SECRET_COMMAND and SECRET_ARGUMENT in command.args:
            command.args[SECRET_ARGUMENT] = HIDDEN

    wica.on_agent_command_started.subscribe(mask)
    wica.on_agent_command.subscribe(mask)


@dataclass(frozen=True)
class LinesView:
    """The last line each side said; empty before it has said anything."""

    player: str = ""
    host: str = ""


class LastLines:
    """The players' last line and the host's, for the subtitles (specs/page.md, "The
    conversation"): the last line heard (``speech_input``) or typed (``typed_input``), whichever
    is registered. Written from the session's loop, read from the page's threads."""

    def __init__(self, wica: Wica) -> None:
        self._lock = threading.Lock()
        self._player = ""
        self._host = ""
        # Async, so it runs on the loop in version order (a sync listener goes to a thread pool).
        for key in (SPEECH_INPUT, TYPED_INPUT):
            if wica.world.is_registered(key):
                wica.world.add_listener(key, self._on_utterance)
        wica.on_agent_command.subscribe(self._on_command)

    async def _on_utterance(self, entry: WorldEntry) -> None:
        value = entry.current.value
        if isinstance(value, str) and value.strip():
            with self._lock:
                self._player = value.strip()

    def _on_command(self, command: CommandIssued) -> None:
        # An output's event carries its whole line once its body is complete.
        text = str(command.args.get("text", "")).strip() if command.is_output else ""
        if text:
            with self._lock:
                self._host = text

    def snapshot(self) -> LinesView:
        with self._lock:
            return LinesView(player=self._player, host=self._host)
