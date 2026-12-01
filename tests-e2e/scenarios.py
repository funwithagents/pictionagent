"""The three rounds (specs/e2e.md, "The rounds"), written once and played on every setup.

Outcomes and the reveal are read through `snapshot()`, as the page reads them; the secret and the
Commands issued are read from the World and the agent's events, which the page never does. In the
spoken setups, each line is first checked to have reached `player_utterance` (the recognition),
then the host's reaction is checked (the model): a recognition failure then shows as one.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass

from player import Player, secret
from support import FIXED_POINTS, InputLog, failed_checks, issued, wait_until
from wica.testing import TestRun

from pictionagent import world as w
from pictionagent.controller import GameController
from pictionagent.conversation import HIDDEN
from pictionagent.drawer import segments_of
from pictionagent.world import DrawingStatus, RoundOutcome

# How long a host gets to react to one line, and a whole round's bound.
REACT_S = 60.0
HEARD_S = 30.0
ATTEMPTS = 3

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


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z]+", text.lower()))


def say(e2e: E2E, text: str) -> None:
    """Say *text* once the host can take it, and, when spoken, check it was heard."""
    ready = e2e.run.wait_for("ready", within=REACT_S)
    assert ready.ok, ready.detail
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
    model may answer with a plain line and then wait."""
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
    """Before the round ends: no reveal on the board, `set_item` masked, and the item nowhere in
    what the host showed (its lines, private text, Commands and results)."""
    assert e2e.controller.snapshot().round.reveal is None
    shown = _conversation(e2e)
    assert HIDDEN in shown, "set_item is not shown masked"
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


def guessed(e2e: E2E) -> None:
    """Ask to play; once the drawing runs, say the secret: the drawing stops, the round is guessed."""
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
    _walked(e2e, ["set_item", "generate_drawing", "start_drawing", "end_round"])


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
            "set_item",
            "generate_drawing",
            "start_drawing",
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
