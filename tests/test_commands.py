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
from wica.guards import ModelResponse, ProposedCommand, Retry

from pictionagent import commands as commands_module
from pictionagent import world as w
from pictionagent.commands import (
    announced_drawing,
    build_celebrate,
    build_commands,
)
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
        voice_busy: Callable[[], bool] | None = None,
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
            for fn in build_commands(
                world, self.drawer, generate=generate, voice_busy=voice_busy
            )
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

    def open(self) -> None:
        assert self("set_category", "animals").startswith("Category set to Animals.")

    def begin(self, item: str = "giraffe") -> Any:
        """Start drawing *item*; the running drawing's future."""
        return self.start("draw_item", item)

    def draw(self, item: str = "giraffe") -> str:
        """Draw *item* to its end; the drawing's reply."""
        return self.begin(item).result(5)


@pytest.fixture
def game(loop: asyncio.AbstractEventLoop, world: World) -> Iterator[Game]:
    yield Game(loop, world)


class Gate:
    """A generator that waits to be released, so a test can act while the picture is prepared."""

    def __init__(self) -> None:
        self.concepts: list[str] = []
        self._release = threading.Event()

    def __call__(self, concept: str) -> GeneratedDrawing:
        self.concepts.append(concept)
        assert self._release.wait(5), "the generator was never released"
        return fixed_generate(concept)

    def release(self) -> None:
        self._release.set()


@pytest.fixture
def gate() -> Iterator[Gate]:
    gate = Gate()
    yield gate
    gate.release()


@pytest.fixture
def slow_game(loop: asyncio.AbstractEventLoop, world: World) -> Iterator[Game]:
    """Segments paced at 50 ms, so a test can act while the drawing runs."""
    yield Game(loop, world, delay_ms=50)


# --- Whole rounds ---------------------------------------------------------------------------------


def test_a_guessed_round(slow_game: Game) -> None:
    game = slow_game
    game.open()
    game.phase_is(GamePhase.CHOOSING)

    drawing = game.begin("giraffe")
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
    game.open()

    assert game.draw("giraffe").startswith("Drew all 4 segments.")
    assert game.world.get(w.DRAWING_STATUS) is DrawingStatus.DONE
    game.phase_is(GamePhase.DRAWING)
    assert game.segments == segments_of(SQUARE)

    assert "is up" in game("start_grace_period", 0)
    assert game.world.get(w.GRACE_STATUS) is GraceStatus.EXPIRED
    game.phase_is(GamePhase.GRACE)

    assert game("end_round", "revealed").startswith("Round ended (revealed).")
    game.phase_is(GamePhase.RESOLVED)


def test_a_second_round_keeps_the_category_and_starts_blank(game: Game) -> None:
    game.open()
    game.draw("giraffe")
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

    category = game("set_category", "Animals")
    assert "call draw_item" in category
    assert "a few words in the same response" in category
    drawn = game("draw_item", "giraffe")
    assert drawn.startswith("Drew all 4 segments.") and "giraffe" not in drawn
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

    drawing = game.begin("cat")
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
    game.open()

    assert game("end_round", "guessed").startswith("Round ended (guessed).")
    assert "already over" in game("end_round", "revealed")
    assert game.world.get(w.ROUND_OUTCOME) is RoundOutcome.GUESSED


def test_end_round_stops_a_running_drawing(slow_game: Game) -> None:
    game = slow_game
    game.open()
    drawing = game.begin("giraffe")
    wait_for(lambda: len(game.segments) >= 1)

    game("end_round", "guessed")

    assert drawing.result(5).startswith("Stopped after")
    assert game.world.get(w.DRAWING_STATUS) is DrawingStatus.STOPPED
    game.phase_is(GamePhase.RESOLVED)


def test_end_round_stops_a_running_countdown(game: Game) -> None:
    game.open()
    game.draw("giraffe")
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


class Voice:
    """The host's voice as the countdown sees it: speaking until a test says it has finished."""

    def __init__(self) -> None:
        self.speaking = True

    def __call__(self) -> bool:
        return self.speaking


def test_the_countdown_starts_once_its_announcement_has_been_heard(
    loop: asyncio.AbstractEventLoop, world: World
) -> None:
    """The players get every announced second, counted from the end of the line that tells them:
    while it plays the round is in its grace phase, guessing open, with no end yet; once it has
    been heard the countdown runs its whole length."""
    voice = Voice()
    game = Game(loop, world, voice_busy=voice)
    grace = game.start("start_grace_period", 1)
    wait_for(lambda: world.get(w.GRACE_STATUS) is GraceStatus.RUNNING)
    game.phase_is(GamePhase.GRACE)

    threading.Event().wait(0.3)  # still speaking: no end, nothing expired
    assert world.get(w.GRACE_ENDS_AT) is None
    assert not grace.done()

    heard = datetime.now(UTC)
    voice.speaking = False
    wait_for(lambda: world.get(w.GRACE_ENDS_AT) is not None)
    assert world.get(w.GRACE_ENDS_AT) >= heard + timedelta(seconds=1)

    assert "is up" in grace.result(5)
    assert datetime.now(UTC) >= heard + timedelta(seconds=1)
    assert world.get(w.GRACE_STATUS) is GraceStatus.EXPIRED


def test_a_right_guess_during_the_announcement_cancels_the_countdown(
    loop: asyncio.AbstractEventLoop, world: World
) -> None:
    game = Game(loop, world, voice_busy=Voice())
    grace = game.start("start_grace_period", 30)
    wait_for(lambda: world.get(w.GRACE_STATUS) is GraceStatus.RUNNING)

    game("stop_grace_period")

    assert grace.result(5) == "Grace period stopped — end the round."
    assert world.get(w.GRACE_STATUS) is GraceStatus.CANCELLED
    assert world.get(w.GRACE_ENDS_AT) is None  # it never started counting


def test_a_voice_that_never_finishes_does_not_freeze_the_round(
    loop: asyncio.AbstractEventLoop, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(commands_module, "_HEARD_WAIT_MAX_S", 0.2)
    game = Game(loop, world, voice_busy=Voice())

    assert "is up" in game.start("start_grace_period", 0).result(5)
    assert world.get(w.GRACE_STATUS) is GraceStatus.EXPIRED


def test_a_countdown_says_when_it_ends_and_a_new_round_forgets_it(
    game: Game,
) -> None:
    before = datetime.now(UTC)
    grace = game.start("start_grace_period", 30)
    wait_for(lambda: game.world.get(w.GRACE_ENDS_AT) is not None)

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


def test_draw_item_records_the_secret_and_draws_its_picture(
    loop: asyncio.AbstractEventLoop, world: World
) -> None:
    concepts: list[str] = []
    calling_threads: list[threading.Thread] = []

    def generate(concept: str) -> GeneratedDrawing:
        concepts.append(concept)
        calling_threads.append(threading.current_thread())
        return fixed_generate(concept)

    game = Game(loop, world, generate=generate)

    assert game("draw_item", "giraffe").startswith("Drew all 4 segments.")

    assert world.get(w.SECRET_ITEM) == "giraffe"
    assert concepts == ["giraffe"]
    # Off the loop: the generator blocks for seconds and must not stall the agent.
    assert calling_threads[0].name != "MainThread"
    assert world.get(w.DRAWING_POINTS) == SQUARE
    assert world.get(w.DRAWING_IMAGE) is not None
    assert world.get(w.DRAWING_STATUS) is DrawingStatus.DONE
    assert game.segments == segments_of(SQUARE)


def test_draw_item_needs_an_item(game: Game) -> None:
    assert "No item given" in game("draw_item", "  ")
    assert game.world.get(w.SECRET_ITEM) is None
    assert game.world.get(w.DRAWING_STATUS) is None


def test_the_round_is_still_opening_while_the_picture_is_prepared(
    loop: asyncio.AbstractEventLoop, world: World, gate: Gate
) -> None:
    game = Game(loop, world, generate=gate)
    game.open()

    drawing = game.start("draw_item", "giraffe")
    wait_for(lambda: world.get(w.DRAWING_STATUS) is DrawingStatus.GENERATING)

    assert world.get(w.SECRET_ITEM) == "giraffe"
    game.phase_is(GamePhase.CHOOSING)
    assert game.segments == []
    # A second call does not start a second picture.
    assert "already being prepared" in game("draw_item", "cat")
    assert world.get(w.SECRET_ITEM) == "giraffe"

    gate.release()
    assert drawing.result(5).startswith("Drew all 4 segments.")
    assert gate.concepts == ["giraffe"]


def test_a_failing_generator_is_a_sentence_and_the_host_can_draw_another_item(
    loop: asyncio.AbstractEventLoop, world: World
) -> None:
    def generate(concept: str) -> GeneratedDrawing:
        if concept == "giraffe":
            raise ValueError("no traceable outline")
        return fixed_generate(concept)

    game = Game(loop, world, generate=generate)
    game("set_category", "Animals")

    reply = game("draw_item", "giraffe")

    assert "could not be generated" in reply
    assert "no traceable outline" in reply
    assert "giraffe" not in reply
    assert world.get(w.DRAWING_POINTS) is None
    assert world.get(w.DRAWING_STATUS) is None
    assert game.segments == []
    game.phase_is(GamePhase.CHOOSING)

    assert game("draw_item", "cat").startswith("Drew all 4 segments.")
    assert world.get(w.SECRET_ITEM) == "cat"


def test_a_round_ended_while_the_picture_is_prepared_is_not_drawn_into(
    loop: asyncio.AbstractEventLoop, world: World, gate: Gate
) -> None:
    game = Game(loop, world, generate=gate)
    game.open()
    drawing = game.start("draw_item", "giraffe")
    wait_for(lambda: world.get(w.DRAWING_STATUS) is DrawingStatus.GENERATING)

    game("end_round", "cancelled")
    gate.release()

    assert "nothing was drawn" in drawing.result(5)
    assert game.segments == []
    assert world.get(w.DRAWING_POINTS) is None
    game.phase_is(GamePhase.RESOLVED)


def test_a_picture_arriving_in_the_next_round_is_not_drawn_into_it(
    loop: asyncio.AbstractEventLoop, world: World, gate: Gate
) -> None:
    game = Game(loop, world, generate=gate)
    game.open()
    drawing = game.start("draw_item", "giraffe")
    wait_for(lambda: world.get(w.DRAWING_STATUS) is DrawingStatus.GENERATING)

    game("end_round", "cancelled")
    game("start_round")
    gate.release()

    assert "nothing was drawn" in drawing.result(5)
    assert game.segments == []
    assert world.get(w.DRAWING_POINTS) is None
    assert world.get(w.DRAWING_STATUS) is None
    assert world.get(w.SECRET_ITEM) is None


def test_a_round_is_drawn_once(game: Game) -> None:
    game.open()
    game("draw_item", "giraffe")

    assert "already has its drawing" in game(
        "draw_item", "cat"
    )  # drawn, not yet resolved
    game("end_round", "revealed")
    assert "open a new one with start_round" in game("draw_item", "cat")

    assert game.world.get(w.SECRET_ITEM) == "giraffe"
    assert len(game.segments) == 4


def test_a_cancelled_draw_item_leaves_the_round_playable(
    loop: asyncio.AbstractEventLoop, world: World, gate: Gate
) -> None:
    game = Game(loop, world, generate=gate)
    game.open()
    drawing = game.start("draw_item", "giraffe")
    wait_for(lambda: world.get(w.DRAWING_STATUS) is DrawingStatus.GENERATING)

    drawing.cancel()  # as WICA's cancel_command does: the Command's task is cancelled
    wait_for(lambda: world.get(w.DRAWING_STATUS) is None)

    gate.release()
    assert game("draw_item", "cat").startswith("Drew all 4 segments.")
    assert world.get(w.SECRET_ITEM) == "cat"


def test_a_draw_item_cancelled_while_drawing_stops_the_drawing(
    slow_game: Game,
) -> None:
    game = slow_game
    game.open()
    drawing = game.start("draw_item", "giraffe")
    wait_for(lambda: len(game.segments) >= 1)

    drawing.cancel()

    wait_for(lambda: game.world.get(w.DRAWING_STATUS) is DrawingStatus.STOPPED)
    game.phase_is(GamePhase.DRAWING)
    assert len(game.segments) < 4


def test_clear_drawing_resets_the_picture_and_leaves_the_round(game: Game) -> None:
    game.open()
    game.draw("giraffe")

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
        "draw_item": ["item"],
        "stop_drawing": [],
        "start_grace_period": ["seconds"],
        "stop_grace_period": [],
        "end_round": ["outcome"],
        "clear_drawing": [],
    }
    assert all(fn.__doc__ for fn in game.commands.values())


# --- The drawing is announced ---------------------------------------------------------------------


def response(*commands: str, say: str = "") -> ModelResponse:
    """A model response calling *commands*, saying *say* to the players (nothing when empty)."""
    return ModelResponse(
        text=f"<say>{say}</say>" if say else "",
        commands=tuple(ProposedCommand(name, {}) for name in commands),
        bound={},
        outputs=(say,) if say else (),
    )


def test_preparing_the_drawing_without_a_word_is_sent_back() -> None:
    guard = announced_drawing()

    rejection = guard(response("draw_item"))

    assert isinstance(rejection, Retry)
    assert "add a few spoken words" in rejection.feedback
    assert rejection.show_response  # the host repeats its tool calls: it must see them


def test_an_announced_drawing_is_accepted() -> None:
    guard = announced_drawing()

    assert guard(response("draw_item", say="I've got one, watch the board!")) is None


def test_only_the_response_preparing_the_drawing_must_speak() -> None:
    guard = announced_drawing()

    assert guard(response("set_category")) is None
    assert guard(response("stop_drawing")) is None
    assert guard(response()) is None


def test_a_second_silent_response_is_accepted_so_the_round_goes_on() -> None:
    guard = announced_drawing()
    silent = response("draw_item")

    assert isinstance(guard(silent), Retry)
    assert guard(silent) is None
    # The next round is held to the rule again.
    assert isinstance(guard(silent), Retry)


# --- The celebration ------------------------------------------------------------------------------


class Body:
    """A body's `play_emotion`: plays the names it knows, refuses the others, as the robot's does."""

    def __init__(self, *known: str) -> None:
        self.known = set(known)
        self.played: list[str] = []

    async def play_emotion(self, name: str) -> str:
        if name not in self.known:
            return f"play_emotion failed: unknown emotion {name!r}."
        self.played.append(name)
        return f"OK — played the {name!r} emotion."


def test_celebrate_plays_one_of_the_configured_emotions() -> None:
    body = Body("success1", "proud3", "sad1")
    celebrate = build_celebrate(body.play_emotion, ["success1", "proud3"])

    assert asyncio.run(celebrate()) == "OK — celebrated."

    assert len(body.played) == 1
    assert body.played[0] in {"success1", "proud3"}


def test_celebrate_never_plays_the_same_emotion_twice_in_a_row() -> None:
    body = Body("success1", "proud3")
    celebrate = build_celebrate(body.play_emotion, ["success1", "proud3"])

    for _ in range(20):
        asyncio.run(celebrate())

    assert all(a != b for a, b in zip(body.played, body.played[1:], strict=False))
    assert set(body.played) == {"success1", "proud3"}


def test_celebrate_skips_an_emotion_the_body_does_not_play() -> None:
    body = Body("proud3")
    celebrate = build_celebrate(body.play_emotion, ["nope1", "nope2", "proud3"])

    for _ in range(5):
        assert asyncio.run(celebrate()) == "OK — celebrated."

    assert body.played == ["proud3"] * 5


def test_celebrate_reports_the_body_s_reply_when_nothing_plays() -> None:
    body = Body()
    celebrate = build_celebrate(body.play_emotion, ["nope1"])

    assert asyncio.run(celebrate()).startswith("play_emotion failed")


def test_celebrate_takes_no_argument_so_the_host_picks_nothing() -> None:
    celebrate = build_celebrate(Body().play_emotion, ["success1"])

    assert list(inspect.signature(celebrate).parameters) == []
    assert celebrate.__doc__
