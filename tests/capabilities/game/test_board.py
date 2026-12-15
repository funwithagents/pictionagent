"""The round as the page shows it (specs/page.md, "The board")."""

from __future__ import annotations

import asyncio
import threading
from datetime import UTC, datetime, timedelta

from PIL import Image
from wica import World

from pictionagent.capabilities.game import world as w
from pictionagent.capabilities.game.board import GameBoard
from pictionagent.capabilities.game.drawer import Drawer, Point, segments_of
from pictionagent.capabilities.game.world import GamePhase, RoundOutcome
from tests.support import SQUARE, wait_for


def test_segments_accumulate_and_a_clear_empties_them(world: World) -> None:
    drawer = Drawer(delay_ms=0)
    board = GameBoard(drawer, world)
    before = board.snapshot().version

    asyncio.run(drawer.start_drawing(SQUARE))

    view = board.snapshot()
    assert list(view.segments) == segments_of(SQUARE)
    assert view.version > before

    drawer.clear_drawing()

    assert board.snapshot().segments == ()
    assert board.snapshot().version > view.version


def test_category_phase_and_outcome_follow_the_world(world: World) -> None:
    board = GameBoard(Drawer(delay_ms=0), world)

    world.update(w.SELECTED_CATEGORY, "Animals")
    wait_for(lambda: board.snapshot().phase is GamePhase.CHOOSING)
    world.update(w.ROUND_OUTCOME, RoundOutcome.REVEALED)
    wait_for(lambda: board.snapshot().phase is GamePhase.RESOLVED)

    view = board.snapshot()
    assert view.category == "Animals"
    assert view.outcome is RoundOutcome.REVEALED


def test_the_reveal_waits_for_the_outcome(world: World) -> None:
    board = GameBoard(Drawer(delay_ms=0), world)
    image = Image.new("RGB", (4, 4), "blue")
    world.update(w.SECRET_ITEM, "giraffe")
    world.update(w.DRAWING_IMAGE, image)

    assert board.snapshot().reveal is None

    world.update(w.ROUND_OUTCOME, RoundOutcome.GUESSED)

    reveal = board.snapshot().reveal
    assert reveal is not None
    assert reveal.item == "giraffe"
    assert reveal.image is not None
    assert reveal.image.tobytes() == image.tobytes()


def test_reads_during_a_drawing_are_consistent(world: World) -> None:
    drawer = Drawer(delay_ms=0)
    board = GameBoard(drawer, world)
    points = [Point(float(i), float(i % 7)) for i in range(400)]
    expected = segments_of(points)
    stop = threading.Event()
    bad: list[int] = []

    def read() -> None:
        while not stop.is_set():
            segments = board.snapshot().segments
            if list(segments) != expected[: len(segments)]:
                bad.append(len(segments))

    reader = threading.Thread(target=read)
    reader.start()
    try:
        asyncio.run(drawer.start_drawing(points))
    finally:
        stop.set()
        reader.join()

    assert not bad
    assert list(board.snapshot().segments) == expected


def test_a_running_countdown_shows_the_seconds_left(world: World) -> None:
    board = GameBoard(Drawer(delay_ms=0), world)
    assert board.snapshot().grace_left is None

    world.update(w.GRACE_ENDS_AT, datetime.now(UTC) + timedelta(seconds=12))
    world.update(w.GRACE_STATUS, w.GraceStatus.RUNNING)
    assert board.snapshot().grace_left in (11, 12)

    world.update(w.GRACE_ENDS_AT, datetime.now(UTC) - timedelta(seconds=1))
    assert board.snapshot().grace_left == 0

    world.update(w.GRACE_STATUS, w.GraceStatus.CANCELLED)
    assert board.snapshot().grace_left is None
