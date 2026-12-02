"""The game's Commands (specs/commands.md), each run on the World's loop as the agent runs it."""

from __future__ import annotations

import asyncio
import inspect
import threading
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from wica import World

from pictionagent import world as w
from pictionagent.commands import build_commands
from pictionagent.drawer import Drawer, Segment, segments_of
from pictionagent.drawing_generator import GeneratedDrawing
from pictionagent.world import DrawingStatus, GamePhase, GraceStatus, RoundOutcome
from tests.support import SQUARE, fixed_generate, on_loop, submit, wait_for

Commands = dict[str, Callable[..., Any]]


class Game:
    """The Commands over a World and a Drawer, with what the surfaces received."""

    def __init__(
        self,
        loop: asyncio.AbstractEventLoop,
        world: World,
        *,
        delay_ms: float = 0,
        generate: Callable[[str], GeneratedDrawing] = fixed_generate,
    ) -> None:
        self.loop = loop
        self.world = world
        self.drawer = Drawer(delay_ms=delay_ms)
        self.segments: list[Segment] = []
        self.clears = 0
        self.drawer.segment_drawn.subscribe(self.segments.append)
        self.drawer.drawing_cleared.subscribe(self._cleared)
        self.commands: Commands = {
            fn.__name__: fn
            for fn in build_commands(world, self.drawer, generate=generate)
        }

    def _cleared(self, _payload: None) -> None:
        self.clears += 1

    def __call__(self, name: str, *args: Any) -> str:
        return on_loop(self.loop, self.commands[name], *args)

    def start(self, name: str, *args: Any) -> Any:
        """Start a long-running Command and return its future."""
        return submit(self.loop, self.commands[name], *args)

    def phase_is(self, phase: GamePhase) -> None:
        wait_for(lambda: self.world.get(w.GAME_PHASE) == phase)

    def open_and_generate(self, item: str = "giraffe") -> None:
        assert self("set_category", "animals").startswith("Category set to Animals.")
        self("set_item", item)
        assert self("generate_drawing").startswith("Generated a drawing of 4 points")


@pytest.fixture
def game(loop: asyncio.AbstractEventLoop, world: World) -> Iterator[Game]:
    yield Game(loop, world)


@pytest.fixture
def slow_game(loop: asyncio.AbstractEventLoop, world: World) -> Iterator[Game]:
    """Segments paced at 50 ms, so a test can act while the drawing runs."""
    yield Game(loop, world, delay_ms=50)


# --- Whole rounds ---------------------------------------------------------------------------------


def test_a_guessed_round(slow_game: Game) -> None:
    game = slow_game
    game.open_and_generate()
    game.phase_is(GamePhase.CHOOSING)

    drawing = game.start("start_drawing")
    wait_for(lambda: len(game.segments) >= 1)
    game.phase_is(GamePhase.DRAWING)

    # A player guesses right: stop, then end.
    assert game("stop_drawing").startswith("Stopping")
    summary = drawing.result(5)
    assert summary.startswith("Stopped after")
    assert game.world.get(w.DRAWING_STATUS) is DrawingStatus.STOPPED
    game.phase_is(GamePhase.DRAWING)

    assert game("end_round", "guessed").startswith("Round ended (guessed).")
    assert game.world.get(w.ROUND_OUTCOME) is RoundOutcome.GUESSED
    game.phase_is(GamePhase.RESOLVED)
    assert 1 <= len(game.segments) < 4
    assert game.segments == segments_of(SQUARE)[: len(game.segments)]


def test_a_revealed_round(game: Game) -> None:
    game.open_and_generate()

    assert game("start_drawing").startswith("Drew all 4 segments.")
    assert game.world.get(w.DRAWING_STATUS) is DrawingStatus.DONE
    game.phase_is(GamePhase.DRAWING)
    assert game.segments == segments_of(SQUARE)

    assert "is up" in game("start_grace_period", 0)
    assert game.world.get(w.GRACE_STATUS) is GraceStatus.EXPIRED
    game.phase_is(GamePhase.GRACE)

    assert game("end_round", "revealed").startswith("Round ended (revealed).")
    game.phase_is(GamePhase.RESOLVED)


def test_a_second_round_keeps_the_category_and_starts_blank(game: Game) -> None:
    game.open_and_generate()
    game("start_drawing")
    game("end_round", "revealed")
    clears_before = game.clears

    assert game("start_round").startswith("New round opened")

    assert game.world.get(w.SELECTED_CATEGORY) == "Animals"
    for key in (
        w.SECRET_ITEM,
        w.ROUND_OUTCOME,
        w.GRACE_STATUS,
        w.DRAWING_POINTS,
        w.DRAWING_IMAGE,
        w.DRAWING_STATUS,
    ):
        assert game.world.get(key) is None, key
    assert game.clears == clears_before + 1
    game.phase_is(GamePhase.CHOOSING)


# --- The round's Commands -------------------------------------------------------------------------


def test_set_category_accepts_any_casing_and_stores_the_canonical_form(
    game: Game,
) -> None:
    assert game("set_category", "  vEHICLES ").startswith("Category set to Vehicles.")
    assert game.world.get(w.SELECTED_CATEGORY) == "Vehicles"


def test_each_reply_names_the_next_move_and_what_to_tell_the_players(
    loop: asyncio.AbstractEventLoop, world: World
) -> None:
    game = Game(loop, world)
    game.commands = {
        fn.__name__: fn
        for fn in build_commands(
            world, game.drawer, generate=fixed_generate, grace_seconds=25
        )
    }

    assert "set_item" in game("set_category", "Animals")
    item = game("set_item", "giraffe")
    assert "call generate_drawing" in item and "giraffe" not in item
    generated = game("generate_drawing")
    assert "tell the players the drawing is starting" in generated
    assert "call start_drawing" in generated
    drawn = game("start_drawing")
    assert drawn.startswith("Drew all 4 segments.")
    assert "25 seconds left to guess" in drawn
    assert "start_grace_period(25)" in drawn
    up = game("start_grace_period", 0)
    assert "tell the players time is up" in up and 'end_round("revealed")' in up
    assert "offer another round" in game("end_round", "revealed")


def test_set_category_refuses_one_off_the_list(game: Game) -> None:
    reply = game("set_category", "Fruits")

    assert "not an available category" in reply
    assert "Animals, Monuments, Vehicles" in reply
    assert game.world.get(w.SELECTED_CATEGORY) is None


def test_start_round_is_refused_while_a_round_is_live(slow_game: Game) -> None:
    game = slow_game
    game("set_category", "Animals")
    assert "still in progress" in game("start_round")  # choosing

    game("set_item", "cat")
    game("generate_drawing")
    drawing = game.start("start_drawing")
    wait_for(lambda: len(game.segments) >= 1)
    assert "still in progress" in game("start_round")  # drawing

    drawing.result(5)
    grace = game.start("start_grace_period", 30)
    wait_for(lambda: game.world.get(w.GRACE_STATUS) is GraceStatus.RUNNING)
    assert "still in progress" in game("start_round")  # grace
    assert game.world.get(w.SECRET_ITEM) == "cat"

    game("end_round", "cancelled")
    grace.result(5)
    assert game("start_round").startswith("New round opened")


def test_start_round_from_idle_opens_one(game: Game) -> None:
    assert game("start_round").startswith("New round opened")


def test_end_round_refuses_an_unknown_outcome(game: Game) -> None:
    assert "not an outcome" in game("end_round", "won")
    assert game.world.get(w.ROUND_OUTCOME) is None


def test_end_round_is_first_writer_wins(game: Game) -> None:
    game.open_and_generate()

    assert game("end_round", "guessed").startswith("Round ended (guessed).")
    assert "already over" in game("end_round", "revealed")
    assert game.world.get(w.ROUND_OUTCOME) is RoundOutcome.GUESSED


def test_end_round_stops_a_running_drawing(slow_game: Game) -> None:
    game = slow_game
    game.open_and_generate()
    drawing = game.start("start_drawing")
    wait_for(lambda: len(game.segments) >= 1)

    game("end_round", "guessed")

    assert drawing.result(5).startswith("Stopped after")
    assert game.world.get(w.DRAWING_STATUS) is DrawingStatus.STOPPED
    game.phase_is(GamePhase.RESOLVED)


def test_end_round_stops_a_running_countdown(game: Game) -> None:
    game.open_and_generate()
    game("start_drawing")
    grace = game.start("start_grace_period", 30)
    wait_for(lambda: game.world.get(w.GRACE_STATUS) is GraceStatus.RUNNING)

    game("end_round", "guessed")

    assert grace.result(5) == "Grace period stopped — end the round."
    assert game.world.get(w.GRACE_STATUS) is GraceStatus.CANCELLED


# --- The countdown --------------------------------------------------------------------------------


def test_a_countdown_expires_on_its_own(game: Game) -> None:
    reply = game("start_grace_period", 0)

    assert reply.startswith("The 0-second grace period is up.")
    assert game.world.get(w.GRACE_STATUS) is GraceStatus.EXPIRED


def test_a_stopped_countdown_is_cancelled_never_expired(game: Game) -> None:
    grace = game.start("start_grace_period", 30)
    wait_for(lambda: game.world.get(w.GRACE_STATUS) is GraceStatus.RUNNING)

    assert game("stop_grace_period") == "Stopping the grace period."

    assert grace.result(5) == "Grace period stopped — end the round."
    assert game.world.get(w.GRACE_STATUS) is GraceStatus.CANCELLED


def test_a_stale_stop_does_not_shorten_the_next_countdown(game: Game) -> None:
    game("stop_grace_period")  # nothing running

    grace = game.start("start_grace_period", 1)
    wait_for(lambda: game.world.get(w.GRACE_STATUS) is GraceStatus.RUNNING)

    assert "is up" in grace.result(5)
    assert game.world.get(w.GRACE_STATUS) is GraceStatus.EXPIRED


def test_a_countdown_says_when_it_ends_and_a_new_round_forgets_it(
    game: Game,
) -> None:
    before = datetime.now(UTC)
    grace = game.start("start_grace_period", 30)
    wait_for(lambda: game.world.get(w.GRACE_STATUS) is GraceStatus.RUNNING)

    ends_at = game.world.get(w.GRACE_ENDS_AT)
    assert ends_at is not None
    assert (
        before + timedelta(seconds=30)
        <= ends_at
        <= datetime.now(UTC) + timedelta(seconds=30)
    )

    game("end_round", "guessed")
    grace.result(5)
    game("start_round")

    assert game.world.get(w.GRACE_ENDS_AT) is None


# --- The drawing ----------------------------------------------------------------------------------


def test_generate_drawing_needs_an_item(game: Game) -> None:
    assert "call set_item first" in game("generate_drawing")
    assert game.world.get(w.DRAWING_STATUS) is None


def test_generate_drawing_draws_the_stored_secret(
    loop: asyncio.AbstractEventLoop, world: World
) -> None:
    concepts: list[str] = []
    calling_threads: list[threading.Thread] = []

    def generate(concept: str) -> GeneratedDrawing:
        concepts.append(concept)
        calling_threads.append(threading.current_thread())
        return fixed_generate(concept)

    game = Game(loop, world, generate=generate)
    game("set_item", "giraffe")

    game("generate_drawing")

    assert concepts == ["giraffe"]
    # Off the loop: the generator blocks for seconds and must not stall the agent.
    assert calling_threads[0].name != "MainThread"
    assert world.get(w.DRAWING_POINTS) == SQUARE
    assert world.get(w.DRAWING_IMAGE) is not None
    assert world.get(w.DRAWING_STATUS) is DrawingStatus.READY


def test_a_failing_generator_is_a_sentence_and_leaves_no_drawing(
    loop: asyncio.AbstractEventLoop, world: World
) -> None:
    def generate(concept: str) -> GeneratedDrawing:
        raise ValueError("no traceable outline")

    game = Game(loop, world, generate=generate)
    game("set_category", "Animals")
    game("set_item", "giraffe")

    reply = game("generate_drawing")

    assert "could not be generated" in reply
    assert "no traceable outline" in reply
    assert world.get(w.DRAWING_POINTS) is None
    assert world.get(w.DRAWING_STATUS) is None
    game.phase_is(GamePhase.CHOOSING)


def test_start_drawing_needs_a_ready_drawing(game: Game) -> None:
    assert "generate_drawing first" in game("start_drawing")

    game.open_and_generate()
    game("start_drawing")
    # Done, not ready: the same drawing is not replayed.
    assert "generate_drawing first" in game("start_drawing")
    assert len(game.segments) == 4


def test_clear_drawing_resets_the_picture_and_leaves_the_round(game: Game) -> None:
    game.open_and_generate()
    game("start_drawing")

    assert game("clear_drawing") == "Drawing cleared."

    assert game.world.get(w.DRAWING_POINTS) is None
    assert game.world.get(w.DRAWING_IMAGE) is None
    assert game.world.get(w.DRAWING_STATUS) is None
    assert game.world.get(w.SECRET_ITEM) == "giraffe"
    assert game.world.get(w.SELECTED_CATEGORY) == "Animals"
    assert game.clears == 1


# --- What the model sees of them ------------------------------------------------------------------


def test_the_commands_take_only_game_arguments(game: Game) -> None:
    parameters = {
        name: list(inspect.signature(fn).parameters)
        for name, fn in game.commands.items()
    }

    assert parameters == {
        "start_round": [],
        "set_category": ["category"],
        "set_item": ["item"],
        "generate_drawing": [],
        "start_drawing": [],
        "stop_drawing": [],
        "start_grace_period": ["seconds"],
        "stop_grace_period": [],
        "end_round": ["outcome"],
        "clear_drawing": [],
    }
    assert all(fn.__doc__ for fn in game.commands.values())
