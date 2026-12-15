"""What the page shows of the round (specs/page.md, "The board").

``GameBoard`` follows the ``Drawer``'s two events and the round's World entries, and hands the page
one frozen ``RoundView`` per read. It is written from the session's loop and read from the page's
threads, so every access holds its lock. The item and the image it was traced from are read only
once the round is resolved: before that, ``reveal`` is ``None`` whatever the World holds.
"""

from __future__ import annotations

import math
import threading
from dataclasses import dataclass
from datetime import UTC, datetime

from PIL import Image
from wica import World, WorldEntry

from pictionagent.capabilities.game import world as w
from pictionagent.capabilities.game.drawer import Drawer, Segment


@dataclass(frozen=True)
class Reveal:
    """The end of a round: what the host drew, and the picture it was traced from."""

    item: str | None
    image: Image.Image | None


@dataclass(frozen=True)
class RoundView:
    """The round as the page shows it. ``version`` moves on every change; ``grace_left``, the
    whole seconds left of a running countdown, moves with the clock and is not versioned."""

    segments: tuple[Segment, ...] = ()
    category: str | None = None
    phase: w.GamePhase = w.GamePhase.IDLE
    outcome: w.RoundOutcome | None = None
    reveal: Reveal | None = None
    version: int = 0
    grace_left: int | None = None


# The entries whose change the page redraws for.
_WATCHED = (w.SELECTED_CATEGORY, w.GAME_PHASE, w.ROUND_OUTCOME)


class GameBoard:
    """The drawing and the round, as the page reads them."""

    def __init__(self, drawer: Drawer, world: World) -> None:
        self._world = world
        self._lock = threading.Lock()
        self._segments: list[Segment] = []
        self._version = 0
        drawer.segment_drawn.subscribe(self._on_segment)
        drawer.drawing_cleared.subscribe(self._on_cleared)

    def watch(self) -> None:
        """Follow the round's entries. WICA's World takes a listener only on a registered key, so
        the game's producer calls this once its entries are in (capability.py)."""
        for key in _WATCHED:
            self._world.add_listener(key, self._on_entry)

    def unwatch(self) -> None:
        for key in _WATCHED:
            self._world.remove_listener(key, self._on_entry)

    def _bump(self) -> None:
        self._version += 1

    def _on_segment(self, segment: Segment) -> None:
        with self._lock:
            self._segments.append(segment)
            self._bump()

    def _on_cleared(self, _payload: None) -> None:
        with self._lock:
            self._segments.clear()
            self._bump()

    def _on_entry(self, _entry: WorldEntry) -> None:
        with self._lock:
            self._bump()

    def snapshot(self) -> RoundView:
        """The round now. The reveal is read from the World at this moment, and only when an
        outcome is committed."""
        world = self._world
        outcome = world.get(w.ROUND_OUTCOME)
        reveal = (
            Reveal(item=world.get(w.SECRET_ITEM), image=world.get(w.DRAWING_IMAGE))
            if outcome is not None
            else None
        )
        ends_at = world.get(w.GRACE_ENDS_AT)
        grace_left = (
            max(0, math.ceil((ends_at - datetime.now(UTC)).total_seconds()))
            if world.get(w.GRACE_STATUS) is w.GraceStatus.RUNNING
            and ends_at is not None
            else None
        )
        with self._lock:
            return RoundView(
                segments=tuple(self._segments),
                category=world.get(w.SELECTED_CATEGORY),
                phase=world.get(w.GAME_PHASE) or w.GamePhase.IDLE,
                outcome=outcome,
                reveal=reveal,
                version=self._version,
                grace_left=grace_left,
            )
