"""The World-free playback device (specs/drawing.md): the point and segment model, and the
``Drawer``, which walks a point list segment by segment — pace, then publish — honouring a
graceful stop.

The ``Drawer`` publishes on two public events built on WICA's ``Event[T]``: ``segment_drawn``
(one per drawn segment) and ``drawing_cleared``. It owns its stop signal and its one-drawing-at-a-
time guard as private state, takes explicit arguments, returns values, and never touches the
World: the drawing Commands that wrap it do the World I/O (specs/commands.md).
"""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from typing import NamedTuple

from wica import Event

# The default pace of one segment, in milliseconds. It stands in for a physical tool's motion and
# gives the drawing its progressive "being drawn" feel; `Drawer(delay_ms=0)` disables it for tests.
SEGMENT_DELAY_MS: float = 250.0


class Point(NamedTuple):
    """A point in the generator's fixed 512x512 space. The engine only pairs points into
    segments; it attaches no meaning to the space."""

    x: float
    y: float


# A drawn line: the two endpoints the `Drawer` publishes together on `segment_drawn`.
type Segment = tuple[Point, Point]


def segments_of(points: Sequence[Point]) -> list[Segment]:
    """Consecutive point pairs plus the closing segment (last -> first): N points make a single
    closed polygon of N segments. Fewer than two points make none."""
    if len(points) < 2:
        return []
    pairs = [(points[i], points[i + 1]) for i in range(len(points) - 1)]
    pairs.append((points[-1], points[0]))
    return pairs


class Drawer:
    """Plays back point lists one at a time, publishing each segment once it has been paced.

    - ``segment_drawn: Event[Segment]`` — once per segment during playback.
    - ``drawing_cleared: Event[None]`` — when ``clear_drawing()`` is called.

    One ``Drawer`` is reused across rounds; its stop signal is cleared at the start of each
    drawing, so a stop that arrived with nothing drawing never stops the next one.
    """

    def __init__(self, delay_ms: float = SEGMENT_DELAY_MS) -> None:
        self.segment_drawn: Event[Segment] = Event()
        self.drawing_cleared: Event[None] = Event()
        self._delay_ms = delay_ms
        self._stop = asyncio.Event()
        self._drawing = False

    async def start_drawing(self, points: Sequence[Point]) -> str:
        """Play *points* back: for each segment, check the stop signal, pace, then publish.

        Returns how it ended — ``"Drew all N segments."`` or ``"Stopped after i/N segments."`` —
        the summary the ``start_drawing`` Command turns into ``drawing_status``. Raises
        ``RuntimeError`` if a drawing is already in progress on this device."""
        if self._drawing:
            raise RuntimeError("a drawing is already in progress")
        self._drawing = True
        self._stop.clear()
        try:
            segments = segments_of(points)
            total = len(segments)
            for i, segment in enumerate(segments):
                if self._stop.is_set():
                    return f"Stopped after {i}/{total} segments."
                # Pace: where a physical tool would draw the segment, its motion being the delay.
                await asyncio.sleep(self._delay_ms / 1000)
                self.segment_drawn.emit(segment)
            return f"Drew all {total} segments."
        finally:
            self._drawing = False

    def stop_drawing(self) -> None:
        """Ask a running drawing to finish at the next segment boundary. Harmless when nothing
        draws: the next ``start_drawing`` clears the signal first."""
        self._stop.set()

    def clear_drawing(self) -> None:
        """Announce that the drawing surfaces should be wiped. Holds no state and does not stop
        a running drawing — that is ``stop_drawing``'s job."""
        self.drawing_cleared.emit(None)
