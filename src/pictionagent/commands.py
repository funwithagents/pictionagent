"""Every game Command (specs/commands.md): the round's lifecycle and the drawing, as plain
functions whose type hints and docstrings are what the model sees as tools.

``build_commands(world, drawer, *, generate)`` closes over the World, the single ``Drawer`` and the
concept-to-points function, so the Commands' signatures carry only real game arguments. With
``world.py``, this is the only module that writes the game's World entries.

Round safety: ``end_round`` is first-writer-wins and stops the round's own running work before
committing; ``start_round`` is refused while a round is live. Both read the phase derived on the
spot from the committed entries. That is sound because the agent, the Commands and the World's
listeners share one cooperative event loop, and ``World.update`` commits synchronously.

A refusal is a returned sentence, never an exception: the host learns what to do instead.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from wica import World

from pictionagent import world as w
from pictionagent.drawer import Drawer
from pictionagent.drawing_generator import GeneratedDrawing

# Turns a concept into a drawing: `generate_points` bound to its token and point count by the
# session, a fake in the fast tests. Blocking — run in a worker thread.
Generate = Callable[[str], GeneratedDrawing]

# The phases in which a round is live; `start_round` is refused in these.
_LIVE_PHASES = frozenset({w.GamePhase.CHOOSING, w.GamePhase.DRAWING, w.GamePhase.GRACE})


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

    def _reset_drawing() -> None:
        """Clear the drawing payload, then tell every surface; state first, so a surface reacting
        to `drawing_cleared` already sees an empty drawing."""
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
                    f"Category set to {canonical}. Say it to the players, and secretly pick an "
                    "item with set_item."
                )
        available = ", ".join(categories) if categories else "(none)"
        return f"{category!r} is not an available category. Choose one of: {available}."

    def set_item(item: str) -> str:
        """Secretly record the item you will draw, within the current category. This is the only
        place the item goes: never say it or write it anywhere else until the round is over."""
        world.update(w.SECRET_ITEM, item)
        # The reply does not repeat the item: the conversation shows every Command's result.
        return (
            "Secret item recorded. Now, in the same response: tell the players you have one in "
            "mind (no hint of what it is), and call generate_drawing."
        )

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

    async def generate_drawing() -> str:
        """Turn the secret item you recorded into a drawing. Call it after set_item has completed
        and before start_drawing; it takes no argument so the picture always matches the secret.
        It takes a moment."""
        item = world.get(w.SECRET_ITEM)
        if not isinstance(item, str) or not item.strip():
            return "No secret item is set — call set_item first, then generate_drawing."
        try:
            drawing = await asyncio.to_thread(generate, item)
        except Exception as exc:  # noqa: BLE001 - any generator failure is the host's to handle
            return (
                f"The drawing could not be generated ({exc}). Pick another item with set_item, "
                "or tell the players."
            )
        world.update(w.DRAWING_POINTS, drawing.points)
        world.update(w.DRAWING_IMAGE, drawing.image)
        world.update(w.DRAWING_STATUS, w.DrawingStatus.READY)
        return (
            f"Generated a drawing of {len(drawing.points)} points; ready to draw. Now, in the same "
            "response: tell the players the drawing is starting and they can guess at any time, "
            "and call start_drawing."
        )

    async def start_drawing() -> str:
        """Draw the generated picture live, line by line. Runs until the drawing finishes or
        stop_drawing halts it; when it finishes on its own, start the grace period."""
        points = world.get(w.DRAWING_POINTS)
        if world.get(w.DRAWING_STATUS) is not w.DrawingStatus.READY or not points:
            return "Nothing to draw yet — call generate_drawing first."
        world.update(w.DRAWING_STATUS, w.DrawingStatus.RUNNING)
        summary = await drawer.start_drawing(points)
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
        set_item,
        generate_drawing,
        start_drawing,
        stop_drawing,
        start_grace_period,
        stop_grace_period,
        end_round,
        clear_drawing,
    ]
