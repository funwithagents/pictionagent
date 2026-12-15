"""Helpers for the opt-in live tier (specs/e2e.md).

A live test needs real keys and, for the spoken setups, real devices. Rather than fail when one is
absent, a test calls `require_env(...)` / `require_device(...)` up front so it *skips* cleanly: you
exercise only what you have. A run that must not skip sets `WICA_E2E_FAIL_ON_MISSING=1`, which
turns each of those skips into a failure naming what is missing.
"""

from __future__ import annotations

import math
import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal, NoReturn

import pytest
from PIL import Image
from wica import World, WorldEntry
from wica.testing import CHECKS, CheckContext, CheckSpec, Finding, TestRun, run_check

from pictionagent.capabilities.game.drawer import Point
from pictionagent.capabilities.game.drawing_generator import GeneratedDrawing

FAIL_ON_MISSING = "WICA_E2E_FAIL_ON_MISSING"


def missing(reason: str) -> NoReturn:
    """Skip the calling test for *reason*, or fail it when the run sets `FAIL_ON_MISSING`."""
    if os.environ.get(FAIL_ON_MISSING) == "1":
        pytest.fail(f"{reason} ({FAIL_ON_MISSING}=1)", pytrace=False)
    pytest.skip(reason)


def require_env(name: str) -> str:
    """Return env var `name`, or skip (fail under `FAIL_ON_MISSING`) if it's unset/empty."""
    value = os.environ.get(name)
    if not value:
        missing(f"{name} not set")
    return value


def is_device(name: str, kind: Literal["input", "output"]) -> bool:
    import sounddevice as sd

    try:
        sd.query_devices(name, kind)
    except ValueError:
        return False
    return True


def require_device(name: str, kind: Literal["input", "output"]) -> str:
    """Return *name* once an audio *kind* device by that name exists, or skip."""
    if not is_device(name, kind):
        missing(f"no {kind} audio device named {name!r}")
    return name


def echo_device(speaker: str | None) -> str | None:
    """The device the room records the host's voice from: `WICA_E2E_ECHO_DEVICE`, else the host's
    *speaker* when it is also an input device (a virtual one), else none (no echo)."""
    named = os.environ.get("WICA_E2E_ECHO_DEVICE") or None
    if named is not None:
        return named
    if speaker is not None and is_device(speaker, "input"):
        return speaker
    return None


def wait_until(predicate: Callable[[], bool], timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return predicate()


# --- The fixed drawing ------------------------------------------------------------------------------

# A 24-point star in the 512x512 space: the rounds' drawing, so the segments drawn are known.
FIXED_POINTS = [
    Point(256 + r * math.cos(k * math.pi / 12), 256 + r * math.sin(k * math.pi / 12))
    for k, r in enumerate(200 if i % 2 == 0 else 110 for i in range(24))
]


def fixed_generate(concept: str) -> GeneratedDrawing:
    """The rounds' generator: the same star whatever the concept, with a stand-in image."""
    return GeneratedDrawing(
        points=list(FIXED_POINTS), image=Image.new("RGB", (64, 64), "white")
    )


# --- What the players said ------------------------------------------------------------------------


@dataclass(frozen=True)
class Delivered:
    t: float
    value: Any


class InputLog:
    """Every value written to some World entries, recorded by a listener on each that is
    registered: what the players say has a short TTL, so the current value alone would miss what
    was delivered."""

    def __init__(self, world: World, *keys: str) -> None:
        self._cond = threading.Condition()
        self._delivered: list[Delivered] = []
        for key in keys:
            if world.is_registered(key):
                world.add_listener(key, self._record)

    def _record(self, entry: WorldEntry) -> None:
        value = entry.current.value
        if value is None:
            return
        with self._cond:
            self._delivered.append(Delivered(time.monotonic(), value))
            self._cond.notify_all()

    def delivered(self) -> list[Any]:
        with self._cond:
            return [d.value for d in self._delivered]

    def wait_for(
        self, predicate: Callable[[Any], bool], *, within: float, after: float = 0.0
    ) -> Any | None:
        """The first value written at or after *after* (monotonic) satisfying *predicate*."""
        deadline = time.monotonic() + within
        with self._cond:
            while True:
                for d in self._delivered:
                    if d.t >= after and predicate(d.value):
                        return d.value
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return None
                self._cond.wait(remaining)


# --- The run's record -----------------------------------------------------------------------------

# What the players say reaches the host through these two inputs: `hearing`'s and the page's.
PLAYER_INPUTS = ("speech_input", "typed_input")

CHECKS_RUN = ("no_failed_reactions", "no_colliding_cancel")


def failed_checks(run: TestRun) -> list[Finding]:
    """WICA's own checks over the whole run; the ones that failed."""
    timeline = run.timeline()
    context = CheckContext(
        output_command_name=run.probe.output_command_name,
        scenario_inputs=PLAYER_INPUTS,
        origin=timeline[0].t if timeline else 0.0,
    )
    findings = [
        run_check(CHECKS[name], CheckSpec(name), timeline, context)
        for name in CHECKS_RUN
    ]
    return [f for f in findings if not f.ok]


def issued(run: TestRun) -> list[tuple[str, dict[str, Any]]]:
    """The Commands the host issued, in order, with their arguments (outputs left out)."""
    return [
        (e.name, dict(e.args or {}))
        for e in run.timeline()
        if e.kind == "command_issued" and e.name and not e.is_output
    ]
