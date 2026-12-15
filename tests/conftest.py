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

from pictionagent.capabilities.game.capability import GameProducer
from pictionagent.capabilities.game.world import game_entries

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
    """The game's World in the production order: its entries registered, the World started, then
    the game's producer started (it seeds the World and derives the phase), as the session does."""
    game_world = World(loop)
    for entry in game_entries():
        game_world.register(
            entry.key,
            entry.type,
            serialize_fn=entry.serialize_fn,
            include_in_prompt=entry.include_in_prompt,
            triggers_llm_call=entry.triggers_llm_call,
            ttl=entry.ttl,
        )
    game_world.start()
    producer = GameProducer(game_world, None, CATEGORIES)
    asyncio.run_coroutine_threadsafe(producer.start(game_world.update), loop).result(5)
    yield game_world
    asyncio.run_coroutine_threadsafe(producer.stop(), loop).result(5)
    game_world.stop()
