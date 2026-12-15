"""The playback device (specs/drawing.md, "The `Drawer`")."""

from __future__ import annotations

import asyncio
import time

import pytest

from pictionagent.capabilities.game.drawer import Drawer, Point, Segment, segments_of

SQUARE = [Point(0, 0), Point(10, 0), Point(10, 10), Point(0, 10)]


def test_points_make_a_closed_polygon() -> None:
    assert segments_of(SQUARE) == [
        (Point(0, 0), Point(10, 0)),
        (Point(10, 0), Point(10, 10)),
        (Point(10, 10), Point(0, 10)),
        (Point(0, 10), Point(0, 0)),
    ]
    assert segments_of([Point(1, 1)]) == []
    assert segments_of([]) == []


def test_a_drawing_publishes_every_segment_in_order() -> None:
    drawer = Drawer(delay_ms=0)
    drawn: list[Segment] = []
    drawer.segment_drawn.subscribe(drawn.append)

    summary = asyncio.run(drawer.start_drawing(SQUARE))

    assert summary == "Drew all 4 segments."
    assert drawn == segments_of(SQUARE)


def test_each_segment_is_paced_before_it_is_published() -> None:
    drawer = Drawer(delay_ms=30)
    stamps: list[float] = []
    drawer.segment_drawn.subscribe(lambda _segment: stamps.append(time.monotonic()))

    started = time.monotonic()
    asyncio.run(drawer.start_drawing(SQUARE))

    assert stamps[0] - started >= 0.025
    assert stamps[-1] - started >= 4 * 0.025


def test_a_stop_ends_the_drawing_at_the_next_segment() -> None:
    drawer = Drawer(delay_ms=0)
    drawn: list[Segment] = []

    def stop_after_two(segment: Segment) -> None:
        drawn.append(segment)
        if len(drawn) == 2:
            drawer.stop_drawing()

    drawer.segment_drawn.subscribe(stop_after_two)

    summary = asyncio.run(drawer.start_drawing(SQUARE))

    assert summary == "Stopped after 2/4 segments."
    assert drawn == segments_of(SQUARE)[:2]


def test_a_stop_with_nothing_drawing_does_not_stop_the_next_drawing() -> None:
    drawer = Drawer(delay_ms=0)
    drawer.stop_drawing()

    assert asyncio.run(drawer.start_drawing(SQUARE)) == "Drew all 4 segments."


def test_only_one_drawing_runs_at_a_time() -> None:
    drawer = Drawer(delay_ms=20)

    async def two_at_once() -> str:
        first = asyncio.create_task(drawer.start_drawing(SQUARE))
        await asyncio.sleep(0)
        with pytest.raises(RuntimeError, match="already in progress"):
            await drawer.start_drawing(SQUARE)
        return await first

    assert asyncio.run(two_at_once()) == "Drew all 4 segments."
    # Once it has finished, the device draws again.
    assert asyncio.run(Drawer(delay_ms=0).start_drawing(SQUARE)).startswith("Drew all")


def test_clearing_only_announces_it() -> None:
    drawer = Drawer(delay_ms=0)
    cleared: list[None] = []
    drawn: list[Segment] = []
    drawer.drawing_cleared.subscribe(cleared.append)
    drawer.segment_drawn.subscribe(drawn.append)

    drawer.clear_drawing()

    assert cleared == [None]
    assert drawn == []
