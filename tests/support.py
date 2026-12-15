"""Helpers shared by the fast tier's tests."""

from __future__ import annotations

import asyncio
import inspect
import threading
from collections.abc import Callable
from concurrent.futures import Future
from typing import Any

from PIL import Image

from pictionagent.capabilities.game.drawer import Point
from pictionagent.capabilities.game.drawing_generator import GeneratedDrawing

# The fixed drawing the fast tests generate: a square, and a tiny stand-in for its source image.
SQUARE = [Point(0, 0), Point(10, 0), Point(10, 10), Point(0, 10)]


def fixed_drawing() -> GeneratedDrawing:
    return GeneratedDrawing(
        points=list(SQUARE), image=Image.new("RGB", (4, 4), "white")
    )


def fixed_generate(concept: str) -> GeneratedDrawing:
    """A `Generate` that draws a square whatever the concept."""
    return fixed_drawing()


def wait_for(condition: Callable[[], bool], timeout: float = 2.0) -> None:
    """Poll *condition* until it holds; fail after *timeout* seconds. Listeners and TTLs run on
    the World's loop, so what they write is observed a moment after the write that caused it."""
    done = threading.Event()
    timer = threading.Timer(timeout, done.set)
    timer.start()
    try:
        while not done.is_set():
            if condition():
                return
            done.wait(0.005)
        assert condition(), f"condition not met within {timeout}s"
    finally:
        timer.cancel()


def submit(
    loop: asyncio.AbstractEventLoop, fn: Callable[..., Any], *args: Any
) -> Future[Any]:
    """Run the Command *fn* on *loop*, as the agent runs it, and return its future: an async
    Command is awaited there, a sync one called there."""

    async def run() -> Any:
        result = fn(*args)
        if inspect.isawaitable(result):
            return await result
        return result

    return asyncio.run_coroutine_threadsafe(run(), loop)


def on_loop(
    loop: asyncio.AbstractEventLoop,
    fn: Callable[..., Any],
    *args: Any,
    timeout: float = 5.0,
) -> Any:
    """Run the Command *fn* on *loop* and wait for its result."""
    return submit(loop, fn, *args).result(timeout)
