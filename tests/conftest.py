"""Fast tier shared fixtures.

The game's World runs on a real event loop on a background thread, as the agent's does in
production: WICA dispatches listeners and expires TTLs on it, and every async Command and every
signal a Command waits on lives on it. Tests run Commands on that loop through
``tests.support.on_loop``, never from the test thread, so they see the same single-loop concurrency
the agent gives them.

Keep this tier deterministic and network-free; anything that hits a real service belongs in
tests-e2e/.
"""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Iterator

import pytest
from wica import World

from pictionagent.world import register_world, seed_world

CATEGORIES = ("Animals", "Monuments", "Vehicles")


@pytest.fixture
def loop() -> Iterator[asyncio.AbstractEventLoop]:
    """A running event loop on a daemon thread, stopped and closed after the test."""
    event_loop = asyncio.new_event_loop()
    thread = threading.Thread(target=event_loop.run_forever, daemon=True)
    thread.start()
    yield event_loop
    event_loop.call_soon_threadsafe(event_loop.stop)
    thread.join(timeout=5)
    event_loop.close()


@pytest.fixture
def world(loop: asyncio.AbstractEventLoop) -> Iterator[World]:
    """The game's World in the production order: registered, started, then seeded."""
    game_world = World(loop)
    register_world(game_world)
    game_world.start()
    seed_world(game_world, categories=CATEGORIES)
    yield game_world
    game_world.stop()
