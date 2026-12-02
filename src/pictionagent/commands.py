"""Every game Command (specs/commands.md): the round's lifecycle and the drawing, as plain
functions whose type hints and docstrings are what the model sees as tools.

``build_commands(world, drawer, *, generate)`` closes over the World, the single ``Drawer`` and the
concept-to-points function, so the Commands' signatures carry only real game arguments. With
``world.py``, this is the only module that writes the game's World entries.

One Command, ``prepare_drawing``, takes the round from the secret to a picture ready to draw: it
records the item and generates its drawing, with no reasoning step in between. ``start_drawing``
is the host's next move, a step of its own so that its announcement comes first
(specs/commands.md, "Few moves to the drawing").

Round safety: ``end_round`` is first-writer-wins and stops the round's own running work before
committing; ``start_round`` is refused while a round is live; a round is drawn once, and a
picture never lands in a round that ended while it was being generated. All read the phase
derived on the spot from the committed entries. That is sound because the agent, the Commands and the World's
listeners share one cooperative event loop, and ``World.update`` commits synchronously.

A refusal is a returned sentence, never an exception: the host learns what to do instead.
"""

from __future__ import annotations

import asyncio
import contextlib
import random
from collections.abc import Callable, Coroutine, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from wica import World
from wica.guards import ModelResponse, ResponseGuard, Retry

from pictionagent import world as w
from pictionagent.drawer import Drawer
from pictionagent.drawing_generator import GeneratedDrawing

# Turns a concept into a drawing: `generate_points` bound to its token and point count by the
# session, a fake in the fast tests. Blocking — run in a worker thread.
Generate = Callable[[str], GeneratedDrawing]

# The phases in which a round is live; `start_round` is refused in these.
_LIVE_PHASES = frozenset({w.GamePhase.CHOOSING, w.GamePhase.DRAWING, w.GamePhase.GRACE})
# The phases in which the round has no drawing yet; `prepare_drawing` is refused in the others.
_BEFORE_DRAWING = frozenset({w.GamePhase.IDLE, w.GamePhase.CHOOSING})


# The Command that opens the drawing: the one the host must announce as it issues it.
ANNOUNCED_COMMAND = "prepare_drawing"

_ANNOUNCE_FEEDBACK = (
    "You called prepare_drawing without a word to the players. Give the same response again, "
    "with the same tool calls, and add one short spoken line: you have one in mind, the drawing "
    "is coming, and they can guess at any time. Do not name the item."
)


def announced_drawing() -> ResponseGuard:
    """A WICA response guard: a response that calls `prepare_drawing` and says nothing to the
    players is sent back once, so the host always speaks before the drawing starts
    (specs/commands.md, "The drawing is announced").

    Once only: a second silent response is accepted, since a rejected reaction issues nothing and
    would leave the round waiting for a drawing that never comes."""
    reminded = False

    def guard(response: ModelResponse) -> Retry | None:
        nonlocal reminded
        prepares = any(c.name == ANNOUNCED_COMMAND for c in response.commands)
        spoken = any(text.strip() for text in response.outputs)
        if not prepares or spoken or reminded:
            reminded = False
            return None
        reminded = True
        return Retry(_ANNOUNCE_FEEDBACK)

    return guard


# A body's Command that plays one named emotion and replies "OK…" when it did.
PlayEmotion = Callable[[str], Coroutine[Any, Any, str]]
PLAY_EMOTION_COMMAND = "play_emotion"


def build_celebrate(
    play_emotion: PlayEmotion, emotions: Sequence[str]
) -> Callable[[], Coroutine[Any, Any, str]]:
    """The `celebrate` Command of a body that plays emotions (specs/commands.md, "The
    celebration"): one of *emotions*, picked here, played through the body's own *play_emotion*.

    Never the same emotion twice in a row when there is a choice. A name the body does not play
    is skipped for the next; when none plays, the reply is the body's last one."""
    last: str | None = None

    async def celebrate() -> str:
        """Celebrate a right guess: plays a short, happy emotion on your body, chosen for you.
        It takes no argument and completes once the emotion has played."""
        nonlocal last
        order = random.sample(list(emotions), len(emotions))
        if last in order and len(order) > 1:
            order.remove(last)
            order.append(last)
        reply = "No celebration emotion is configured."
        for name in order:
            reply = await play_emotion(name)
            if reply.startswith("OK"):
                last = name
                return "OK — celebrated."
        return reply

    return celebrate


def build_commands(
    world: World, drawer: Drawer, *, generate: Generate, grace_seconds: int = 20
) -> list[Callable[..., Any]]:
    """The game's Commands bound to *world*, *drawer* and *generate*, in registration order.

    Each reply ends with the next move and what to tell the players about it: the model reads a
    Command's result right before its next step, which steers it more surely than a rule in its
    system prompt (specs/commands.md, "Replies say what comes next"). *grace_seconds* is the
    countdown the reply after the drawing names."""

    # Wakes a waiting `start_grace_period` early, so an overtaken countdown never writes `expired`
    # into a resolved round, or into the next one. Cleared by each countdown before it arms.
    grace_stop = asyncio.Event()
    # Which drawing the round is on: moved on by every `prepare_drawing` and every reset, so a
    # `prepare_drawing` whose picture arrives after the round moved on knows it is not wanted.
    drawing_turn = 0

    def _reset_drawing() -> None:
        """Clear the drawing payload, then tell every surface; state first, so a surface reacting
        to `drawing_cleared` already sees an empty drawing."""
        nonlocal drawing_turn
        drawing_turn += 1
        world.update(w.DRAWING_POINTS, None)
        world.update(w.DRAWING_IMAGE, None)
        world.update(w.DRAWING_STATUS, None)
        drawer.clear_drawing()

    # --- The round --------------------------------------------------------------------------

    def start_round() -> str:
        """Open a fresh round, when the players want to play again. Clears the previous secret,
        drawing and outcome, and blanks the picture on screen; keeps the current category.

        Refused while a round is still in progress: end it with end_round first."""
        if w.current_phase(world) in _LIVE_PHASES:
            return (
                "A round is still in progress — end it with end_round "
                "(guessed, revealed or cancelled) before opening a new one."
            )
        world.update(w.ROUND_OUTCOME, None)
        world.update(w.GRACE_STATUS, None)
        world.update(w.GRACE_ENDS_AT, None)
        world.update(w.SECRET_ITEM, None)
        _reset_drawing()
        return (
            "New round opened (category kept, previous drawing cleared). Tell the players a new "
            "round is starting."
        )

    def set_category(category: str) -> str:
        """Record the category of this round. It must be one of the available categories (any
        casing); anything else is refused."""
        categories: list[str] = world.get(w.CATEGORIES) or []
        for canonical in categories:
            if canonical.casefold() == category.strip().casefold():
                world.update(w.SELECTED_CATEGORY, canonical)
                return (
                    f"Category set to {canonical}. Say it to the players, then secretly pick an "
                    "item and call prepare_drawing with it."
                )
        available = ", ".join(categories) if categories else "(none)"
        return f"{category!r} is not an available category. Choose one of: {available}."

    async def start_grace_period(seconds: int) -> str:
        """Start the countdown once the drawing has finished on its own, with the number of
        seconds the players have left to guess. When it completes, time is up: reveal and end the
        round. Guessing stays open the whole time."""
        grace_stop.clear()
        # The end first, so a page that sees `running` can already count down to it.
        world.update(w.GRACE_ENDS_AT, datetime.now(UTC) + timedelta(seconds=seconds))
        world.update(w.GRACE_STATUS, w.GraceStatus.RUNNING)
        try:
            await asyncio.wait_for(grace_stop.wait(), timeout=seconds)
        except TimeoutError:
            world.update(w.GRACE_STATUS, w.GraceStatus.EXPIRED)
            return (
                f"The {seconds}-second grace period is up. In the same response: tell the players "
                'time is up, do your reveal build-up, and call end_round("revealed").'
            )
        # Stopped early, by stop_grace_period or by end_round: `cancelled`, never `expired`.
        world.update(w.GRACE_STATUS, w.GraceStatus.CANCELLED)
        return "Grace period stopped — end the round."

    def stop_grace_period() -> str:
        """Stop the running countdown, when a player guesses right during the grace period, before
        you end the round. Does nothing when no countdown runs."""
        grace_stop.set()
        return "Stopping the grace period."

    def end_round(outcome: str) -> str:
        """Conclude the round: "guessed" if a player found the item, "revealed" if time ran out,
        "cancelled" if the players asked to stop. It stops any drawing or countdown still running,
        and shows the players the picture and the item at once — so do any "here is what I drew"
        build-up before calling it."""
        try:
            resolved = w.RoundOutcome(outcome.strip().lower())
        except ValueError:
            return f"{outcome!r} is not an outcome. Use 'guessed', 'revealed' or 'cancelled'."
        if world.get(w.ROUND_OUTCOME) is not None:
            return "The round is already over — its outcome stands."
        drawer.stop_drawing()
        grace_stop.set()
        world.update(w.ROUND_OUTCOME, resolved)
        return (
            f"Round ended ({resolved}). The picture and the item are on screen now: wrap up and "
            "offer another round."
        )

    # --- The drawing --------------------------------------------------------------------------

    async def prepare_drawing(item: str) -> str:
        """Secretly choose the item of this round, within the current category, and prepare its
        drawing: this records your secret item and generates its picture, which takes a couple of
        seconds. In the same response, tell the players you have one in mind and that the drawing
        is coming, to watch it appear and guess at any time. This is the only place the item goes:
        never say it or write it anywhere else until the round is over. When it completes, call
        start_drawing."""
        nonlocal drawing_turn
        if not item.strip():
            return "No item given — call prepare_drawing with the item you chose."
        status = world.get(w.DRAWING_STATUS)
        if status is w.DrawingStatus.GENERATING:
            return "A drawing is already being prepared — wait for it."
        if status is w.DrawingStatus.READY:
            return "The drawing is already prepared — call start_drawing."
        phase = w.current_phase(world)
        if phase is w.GamePhase.RESOLVED:
            return "The round is over — open a new one with start_round, then prepare_drawing."
        if phase not in _BEFORE_DRAWING:
            return "This round already has its drawing — it is drawn once per round."
        drawing_turn += 1
        turn = drawing_turn
        world.update(w.SECRET_ITEM, item)
        world.update(w.DRAWING_STATUS, w.DrawingStatus.GENERATING)
        try:
            drawing = await asyncio.to_thread(generate, item)
        except asyncio.CancelledError:
            # Cancelled (cancel_command, or the session closing): leave the round playable, not
            # stuck on a picture that will never come. A World already stopped refuses the write,
            # and no longer needs it.
            if turn == drawing_turn:
                with contextlib.suppress(RuntimeError):
                    world.update(w.DRAWING_STATUS, None)
            raise
        except Exception as exc:  # noqa: BLE001 - any generator failure is the host's to handle
            if turn == drawing_turn:
                world.update(w.DRAWING_STATUS, None)
            # No reply repeats the item: the conversation shows every Command's result.
            return (
                f"The drawing could not be generated ({exc}). Pick another item with "
                "prepare_drawing, or tell the players."
            )
        if turn != drawing_turn or world.get(w.ROUND_OUTCOME) is not None:
            return "The round moved on before the drawing was ready — nothing was prepared."
        world.update(w.DRAWING_POINTS, drawing.points)
        world.update(w.DRAWING_IMAGE, drawing.image)
        world.update(w.DRAWING_STATUS, w.DrawingStatus.READY)
        return (
            "The drawing is ready. Call start_drawing now, and add nothing to what you already "
            "told the players about it: a new line would cut off the one they are hearing."
        )

    async def start_drawing() -> str:
        """Draw the prepared picture live, line by line. Runs until the drawing finishes or
        stop_drawing halts it; when it finishes on its own, start the grace period."""
        points = world.get(w.DRAWING_POINTS)
        if world.get(w.DRAWING_STATUS) is not w.DrawingStatus.READY or not points:
            return "Nothing to draw yet — call prepare_drawing first."
        world.update(w.DRAWING_STATUS, w.DrawingStatus.RUNNING)
        try:
            summary = await drawer.start_drawing(points)
        except asyncio.CancelledError:
            # Cancelled mid-drawing: the picture stays as far as it got, the round goes on.
            with contextlib.suppress(RuntimeError):
                if world.get(w.DRAWING_STATUS) is w.DrawingStatus.RUNNING:
                    world.update(w.DRAWING_STATUS, w.DrawingStatus.STOPPED)
            raise
        finished = summary.startswith("Drew all")
        world.update(
            w.DRAWING_STATUS,
            w.DrawingStatus.DONE if finished else w.DrawingStatus.STOPPED,
        )
        if not finished:
            return summary
        return (
            f"{summary} The drawing is finished and nobody has guessed yet. Now, in the same "
            f"response: tell the players the drawing is done and they have {grace_seconds} "
            f"seconds left to guess, and call start_grace_period({grace_seconds})."
        )

    def stop_drawing() -> str:
        """Stop the live drawing at the next line, when a player guesses right while you draw.
        The running start_drawing then completes."""
        drawer.stop_drawing()
        return "Stopping the drawing at the next line."

    def clear_drawing() -> str:
        """Wipe the picture from the screen. It does not start or end a round (start_round
        already clears the picture)."""
        _reset_drawing()
        return "Drawing cleared."

    return [
        start_round,
        set_category,
        prepare_drawing,
        start_drawing,
        stop_drawing,
        start_grace_period,
        stop_grace_period,
        end_round,
        clear_drawing,
    ]
