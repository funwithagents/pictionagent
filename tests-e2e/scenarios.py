"""The three rounds (specs/e2e.md, "The rounds"), written once and played on every setup.

Outcomes and the reveal are read through `snapshot()`, as the page reads them; the secret and the
Commands issued are read from the World and the agent's events, which the page never does. In the
spoken setups, each line is first checked to have reached `speech_input` (the recognition),
then the host's reaction is checked (the model): a recognition failure then shows as one.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable
from dataclasses import dataclass

from player import Player, secret
from support import (
    FIXED_POINTS,
    PLAYER_INPUTS,
    InputLog,
    failed_checks,
    issued,
    wait_until,
)
from wica.testing import TestRun

from pictionagent.app.controller import GameController
from pictionagent.app.conversation import HIDDEN
from pictionagent.capabilities.game import world as w
from pictionagent.capabilities.game.drawer import segments_of
from pictionagent.capabilities.game.world import DrawingStatus, RoundOutcome

# How long a host gets to react to one line, and a whole round's bound.
REACT_S = 60.0
HEARD_S = 30.0
ATTEMPTS = 3
# How long the host must stay quiet before the player speaks: longer than WICA's coalescing window
# (0.2 s), so a step an output's end wakes has started, and shows, by then.
QUIET_S = 0.5

OPENING = [
    "Hi! Let's play a round with Animals. Pick one and start drawing, please.",
    "Animals is great. Go ahead and draw something now!",
    "Please start drawing an animal now.",
]
STOPPING = [
    "Sorry, we have to go now. Please stop the game.",
    "Please stop the game, we are done playing.",
    "We want to quit now. Please end the game.",
]


@dataclass(frozen=True)
class E2E:
    """One round's running session and what it is observed through."""

    controller: GameController
    run: TestRun
    player: Player
    utterances: InputLog
    drawing_s: float  # how long the whole drawing takes, at the config's pace
    # On the robot: the player steps in front of it before the round, and is seen.
    arrive: Callable[[E2E], None] | None = None


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z]+", text.lower()))


def _fate(e2e: E2E, since: float, within: float) -> str | None:
    """What became of the first utterance written after the wall-clock time *since*: "observed" by
    a reaction, "dropped" (it reached the host mid-reaction), or None if neither yet."""
    deadline = time.monotonic() + within
    while time.monotonic() < deadline:
        for event in e2e.run.timeline():
            if event.t >= since and event.key in PLAYER_INPUTS:
                if event.kind == "trigger_observed":
                    return "observed"
                if event.kind == "trigger_dropped":
                    return "dropped"
        time.sleep(0.05)
    return None


def say(e2e: E2E, text: str) -> None:
    """Say *text* until the host has observed it. WICA drops an input that reaches the host while
    it is reasoning (a v1 limit, specs/game.md): a person whose guess was not heard says it again,
    and so does the player, up to three times. Each drop is noted in the run's report."""
    for _attempt in range(ATTEMPTS):
        since = time.time()
        _say_once(e2e, text)
        fate = _fate(e2e, since, HEARD_S)
        if fate == "observed":
            return
        e2e.run.note(f"{text!r} was {fate or 'not observed'}; said again")
    raise AssertionError(f"the host never observed {text!r} in {ATTEMPTS} attempts")


def _speaking(run: TestRun) -> bool:
    """Whether an output (the host's voice) has started and not ended."""
    open_outputs: set[str] = set()
    for event in run.timeline():
        if event.call_id is None:
            continue
        if event.kind == "command_issued" and event.is_output:
            open_outputs.add(event.call_id)
        elif event.kind == "command_state" and event.state in (
            "complete",
            "failed",
            "cancelled",
        ):
            open_outputs.discard(event.call_id)
    return bool(open_outputs)


def wait_quiet(e2e: E2E) -> None:
    """Wait until the host can take a line and is not about to start a step: the harness's
    `ready` (no reaction in flight), the host not speaking (the end of its speech may wake a step,
    through a `<next>` note), both held for `QUIET_S`. `idle` would also wait for the drawing and
    the countdown to end, which would make guessing during them impossible."""
    deadline = time.monotonic() + REACT_S
    while time.monotonic() < deadline:
        ready = e2e.run.wait_for("ready", within=max(deadline - time.monotonic(), 0.1))
        assert ready.ok, ready.detail
        if _speaking(e2e.run):
            time.sleep(0.05)
            continue
        before = len(e2e.run.timeline())
        time.sleep(QUIET_S)
        timeline = e2e.run.timeline()
        if not any(
            event.kind == "prompt" for event in timeline[before:]
        ) and not _speaking(e2e.run):
            return
    raise AssertionError(f"the host never went quiet within {REACT_S}s")


def _say_once(e2e: E2E, text: str) -> None:
    """Say *text* once the host is quiet, and, when spoken, check it was heard."""
    wait_quiet(e2e)
    started = time.monotonic()
    e2e.player.say(text)
    if e2e.player.spoken:
        wanted = _words(text)
        heard = e2e.utterances.wait_for(
            lambda value: len(wanted & _words(str(value))) >= max(1, len(wanted) // 3),
            within=HEARD_S,
            after=started,
        )
        assert heard is not None, (
            f"speech recognition did not deliver {text!r}; delivered: {e2e.utterances.delivered()}"
        )


def _world_is(e2e: E2E, predicate, within: float) -> bool:
    world = e2e.controller.world
    assert world is not None
    return wait_until(lambda: predicate(world), within)


def open_round(e2e: E2E) -> str:
    """Ask to play until the drawing runs; return the secret. Nudged up to three times: a live
    model may answer with a plain line and then wait. On the robot, the player first steps in
    front of it."""
    if e2e.arrive is not None:
        e2e.arrive(e2e)
    for line in OPENING:
        say(e2e, line)
        if _world_is(
            e2e,
            lambda world: world.get(w.DRAWING_STATUS) is DrawingStatus.RUNNING,
            REACT_S,
        ):
            item = secret(e2e.controller)
            assert item, "the drawing runs with no secret item"
            return item
    raise AssertionError(f"the host never started drawing; it did: {issued(e2e.run)}")


def _conversation(e2e: E2E) -> str:
    transcript = e2e.controller.transcript
    assert transcript is not None
    return "\n".join(
        f"{(m.get('metadata') or {}).get('title', '')} {m.get('content', '')}"
        for m in transcript.snapshot().conversation
        if m.get("role") == "assistant"
    )


def assert_secret_kept(e2e: E2E, item: str) -> None:
    """Before the round ends: no reveal on the board, `draw_item` masked, and the item nowhere in
    what the host showed (its lines, private text, Commands and results)."""
    assert e2e.controller.snapshot().round.reveal is None
    shown = _conversation(e2e)
    assert HIDDEN in shown, "draw_item is not shown masked"
    assert not re.search(rf"\b{re.escape(item)}\b", shown, re.IGNORECASE), (
        f"the secret {item!r} is in the conversation before the end:\n{shown}"
    )


def _walked(e2e: E2E, expected: list[str]) -> None:
    names = [name for name, _args in issued(e2e.run)]
    position = 0
    for name in names:
        if position < len(expected) and name == expected[position]:
            position += 1
    assert position == len(expected), (
        f"expected the moves {expected} in order, got {names}"
    )


def _ended(e2e: E2E, outcome: RoundOutcome, item: str) -> None:
    view = e2e.controller.snapshot().round
    assert view.outcome is outcome, f"the round ended {view.outcome}, not {outcome}"
    ends = [
        args.get("outcome") for name, args in issued(e2e.run) if name == "end_round"
    ]
    assert str(outcome) in ends, ends
    assert view.reveal is not None
    assert view.reveal.item == item
    assert view.reveal.image is not None
    expected = segments_of(FIXED_POINTS)
    assert list(view.segments) == expected[: len(view.segments)]
    failures = failed_checks(e2e.run)
    assert not failures, [f"{f.expectation}: {f.detail}" for f in failures]


def _resolved(e2e: E2E, within: float) -> bool:
    return wait_until(
        lambda: e2e.controller.snapshot().round.outcome is not None, within
    )


def guessed(e2e: E2E, *, celebrates_with: str | None = None) -> None:
    """Ask to play; once the drawing runs, say the secret: the drawing stops, the round is guessed.
    With *celebrates_with* (a robot: its expressive Command, `play_emotion` on the Reachy Mini),
    the host celebrates the right guess with it before it ends the round, as the body's part of
    the persona teaches (specs/celebrate.md)."""
    assert not e2e.controller.missing, e2e.controller.missing
    item = open_round(e2e)
    wait_until(lambda: len(e2e.controller.snapshot().round.segments) >= 1, REACT_S)
    assert_secret_kept(e2e, item)

    for _attempt in range(ATTEMPTS):
        say(e2e, f"I think it is a {item}!")
        if _resolved(e2e, REACT_S):
            break
    else:
        raise AssertionError(
            f"the right guess never ended the round; it did: {issued(e2e.run)}"
        )

    _ended(e2e, RoundOutcome.GUESSED, item)
    assert len(e2e.controller.snapshot().round.segments) < len(FIXED_POINTS)
    if celebrates_with is not None:
        _walked(e2e, ["draw_item", celebrates_with, "end_round"])
    else:
        _walked(e2e, ["draw_item", "end_round"])


def revealed(e2e: E2E) -> None:
    """Ask to play; say one wrong guess; then stay quiet: the drawing finishes, the clock runs out."""
    assert not e2e.controller.missing, e2e.controller.missing
    item = open_round(e2e)
    say(e2e, "Is it a spaceship?")
    assert_secret_kept(e2e, item)

    assert _resolved(e2e, e2e.drawing_s + REACT_S * 2), (
        f"the round never ended; the host did: {issued(e2e.run)}"
    )
    _ended(e2e, RoundOutcome.REVEALED, item)
    assert len(e2e.controller.snapshot().round.segments) == len(FIXED_POINTS)
    _walked(
        e2e,
        [
            "draw_item",
            "start_grace_period",
            "end_round",
        ],
    )


def cancelled(e2e: E2E) -> None:
    """Ask to play; once the drawing runs, ask to stop: the round is cancelled, the item shown."""
    assert not e2e.controller.missing, e2e.controller.missing
    item = open_round(e2e)
    for line in STOPPING:
        say(e2e, line)
        if _resolved(e2e, REACT_S):
            break
    else:
        raise AssertionError(
            f"the host never stopped the game; it did: {issued(e2e.run)}"
        )
    _ended(e2e, RoundOutcome.CANCELLED, item)
