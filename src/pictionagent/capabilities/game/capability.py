"""The game as a WICA Interaction capability (specs/capability.md).

``GameCapability`` is everything the game is, as one package the session adds next to the body's
capabilities, ``hearing`` and the page: its World entries (world.py), its Commands and their guard
(commands.py), its section of the host's prompt (persona.py), the producer that seeds its World and
keeps ``game_phase`` derived, and the board the page reads. It is built in code once the agent
exists, since its Commands read and write the World.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from wica import World, WorldEntry
from wica_interaction.capability import Capability, Deliver

from pictionagent.capabilities.game import world as w
from pictionagent.capabilities.game.board import GameBoard
from pictionagent.capabilities.game.commands import (
    Generate,
    VoiceBusy,
    announced_drawing,
    build_commands,
)
from pictionagent.capabilities.game.config import GameConfig
from pictionagent.capabilities.game.drawer import Drawer
from pictionagent.capabilities.game.instructions import Setup, game_instructions

logger = logging.getLogger(__name__)

GAME = "pictionagent"


class GameProducer:
    """What the game runs while the agent runs (specs/capability.md, "The producer"). The World
    accepts a write only while the agent runs, and a listener only on a registered key, so both
    wait for ``start``."""

    def __init__(
        self, world: World, board: GameBoard | None, categories: tuple[str, ...]
    ) -> None:
        self._world = world
        self._board = board
        self._categories = categories
        self._deliver: Deliver | None = None

    def _recompute_phase(self, _entry: WorldEntry) -> None:
        # `game_phase` neither triggers the agent nor is a phase input: no wake, no loop.
        deliver = self._deliver
        if deliver is not None:
            deliver(w.GAME_PHASE, w.current_phase(self._world))

    async def start(self, deliver: Deliver) -> None:
        self._deliver = deliver
        deliver(w.CATEGORIES, list(self._categories))
        deliver(w.GAME_PHASE, w.current_phase(self._world))
        for key in w.PHASE_INPUTS:
            self._world.add_listener(key, self._recompute_phase)
        if self._board is not None:
            self._board.watch()

    async def stop(self) -> None:
        self._deliver = None
        for key in w.PHASE_INPUTS:
            self._world.remove_listener(key, self._recompute_phase)
        if self._board is not None:
            self._board.unwatch()


class GameCapability(Capability):
    """The game (specs/capability.md, "The class"). ``drawer`` is the playback device the page's
    canvas follows, ``board`` what the page shows of the round."""

    def __init__(
        self,
        world: World,
        drawer: Drawer,
        *,
        generate: Generate,
        game: GameConfig,
        setup: Setup,
        voice_busy: VoiceBusy | None = None,
    ) -> None:
        """*setup* is what the session holds besides the game, read to word its rules; the game
        calls no other capability. *voice_busy* says whether the host's voice is still speaking: the countdown starts
        once its announcement has been heard."""
        self.drawer = drawer
        self.board = GameBoard(drawer, world)
        commands: list[Callable[..., Any]] = build_commands(
            world,
            drawer,
            generate=generate,
            grace_seconds=game.grace_seconds,
            voice_busy=voice_busy,
        )
        super().__init__(
            GAME,
            "Host a draw-and-guess game: pick an item in a category, draw it, judge the guesses",
            entries=w.game_entries(),
            commands=commands,
            guards=(announced_drawing(),),
            instructions=game_instructions(setup, grace_seconds=game.grace_seconds),
            producer=GameProducer(world, self.board, game.categories),
        )
