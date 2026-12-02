"""The game's World (specs/world.md): its entries and which the model sees, the one transient
input the players feed, and the ``game_phase`` derivation kept current by a listener.

This module touches only WICA's ``World``. The Commands that write these entries are
``commands.py``; the session that registers all of this on a running agent is the controller.
"""

from __future__ import annotations

import enum
from collections.abc import Sequence
from datetime import datetime, timedelta

from PIL import Image
from wica import Content, TextPart, World, WorldEntry

# --- The entry keys, spelt once ------------------------------------------------------------------

CATEGORIES = "categories"
SELECTED_CATEGORY = "selected_category"
SECRET_ITEM = "secret_item"
PLAYER_UTTERANCE = "player_utterance"
GAME_PHASE = "game_phase"
DRAWING_POINTS = "drawing_points"
DRAWING_IMAGE = "drawing_image"
DRAWING_STATUS = "drawing_status"
GRACE_STATUS = "grace_status"
# When a running countdown ends: the page counts it down (specs/page.md, "The countdown").
GRACE_ENDS_AT = "grace_ends_at"
ROUND_OUTCOME = "round_outcome"

# The utterance is transient: the step it triggers observes it, then it is cleared and omitted from
# every later prompt, so a step woken by a Command completing never judges an old guess again.
PLAYER_UTTERANCE_TTL = timedelta(seconds=2)


# --- The state machine ----------------------------------------------------------------------------
#
# Registered with their class as the entry type, so WICA refuses any value that is not a member.
# "Not started" is None (WICA seeds every entry at None).


class GamePhase(enum.StrEnum):
    IDLE = "idle"
    CHOOSING = "choosing"
    DRAWING = "drawing"
    GRACE = "grace"
    RESOLVED = "resolved"


class DrawingStatus(enum.StrEnum):
    GENERATING = "generating"
    RUNNING = "running"
    DONE = "done"
    STOPPED = "stopped"


class GraceStatus(enum.StrEnum):
    RUNNING = "running"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class RoundOutcome(enum.StrEnum):
    GUESSED = "guessed"
    REVEALED = "revealed"
    CANCELLED = "cancelled"


# --- How the shown entries read in the prompt ---------------------------------------------------

# The current phase and the move expected next; static per phase.
PHASE_LINES: dict[GamePhase, str] = {
    GamePhase.IDLE: (
        "Phase: idle — no round is running; say hello and chat. A game starts only when a "
        "player asks for one."
    ),
    GamePhase.CHOOSING: (
        "Phase: choosing — a round is opening; settle the category and tell the players, then "
        "secretly pick an item and draw it with draw_item (once called, its picture is being "
        "prepared: wait for it)."
    ),
    GamePhase.DRAWING: (
        "Phase: drawing — the picture is being drawn live; narrate and judge guesses. On a "
        "correct guess, stop the drawing and end the round; when the drawing finishes on its "
        "own, start the grace period."
    ),
    GamePhase.GRACE: (
        "Phase: grace — the drawing is done and the clock is running; keep judging guesses, "
        "and end_round when it expires (ending the round reveals the picture automatically)."
    ),
    GamePhase.RESOLVED: (
        "Phase: resolved — the round is over and the picture is revealed; wrap up warmly and "
        "invite the next round (start_round keeps the category, set_category to switch), then "
        "wait for the players."
    ),
}


def _serialize_game_phase(
    value: GamePhase | None, previous: GamePhase | None
) -> Content:
    return [TextPart(PHASE_LINES[value if value is not None else GamePhase.IDLE])]


def _serialize_player_utterance(value: str | None, previous: str | None) -> Content:
    # None — nothing said yet, or the utterance expired — renders nothing: WICA omits the entry.
    if value is None:
        return []
    return [TextPart(f'A player just said: "{value}"')]


def _serialize_categories(
    value: list[str] | None, previous: list[str] | None
) -> Content:
    if not value:
        return [TextPart("No categories are available.")]
    return [TextPart("The categories to choose from are: " + ", ".join(value) + ".")]


def _serialize_selected_category(value: str | None, previous: str | None) -> Content:
    if value is None:
        return [TextPart("No category has been chosen for this round yet.")]
    return [TextPart(f"The chosen category for this round is {value}.")]


def _serialize_secret_item(value: str | None, previous: str | None) -> Content:
    if value is None:
        return [TextPart("You haven't chosen a secret item to draw yet.")]
    return [
        TextPart(
            f'Your secret item to draw is "{value}". Keep it secret — never reveal it until '
            "the round is over."
        )
    ]


def _serialize_internal(value: object, previous: object) -> Content:
    # Never rendered (include_in_prompt=False); `register` requires a function all the same.
    return [TextPart(str(value))]


# --- The phase, derived --------------------------------------------------------------------------

# The entries `derive_phase` reads: a change to any of them re-derives `game_phase`.
PHASE_INPUTS = (
    SELECTED_CATEGORY,
    SECRET_ITEM,
    DRAWING_STATUS,
    GRACE_STATUS,
    ROUND_OUTCOME,
)


def derive_phase(
    selected_category: str | None,
    secret_item: str | None,
    drawing_status: DrawingStatus | None,
    grace_status: GraceStatus | None,
    round_outcome: RoundOutcome | None,
) -> GamePhase:
    """The phase, from the round's raw state; the first matching rule wins (specs/world.md).

    ``done`` and ``stopped`` stay in ``drawing``: the drawing has finished or been halted, and the
    move (start the grace clock, or end the round) belongs to that phase. Only ``generating`` — the
    item chosen, its picture not drawn yet — is still ``choosing``."""
    if round_outcome is not None:
        return GamePhase.RESOLVED
    if grace_status is not None:
        return GamePhase.GRACE
    if drawing_status in (
        DrawingStatus.RUNNING,
        DrawingStatus.DONE,
        DrawingStatus.STOPPED,
    ):
        return GamePhase.DRAWING
    if selected_category is not None or secret_item is not None:
        return GamePhase.CHOOSING
    return GamePhase.IDLE


def current_phase(world: World) -> GamePhase:
    """The phase derived on the spot from the committed entries — not the `game_phase` entry,
    whose listener runs asynchronously and may lag a write just made."""
    return derive_phase(*(world.get(key) for key in PHASE_INPUTS))


# --- Setup, split around the World's start ------------------------------------------------------


def register_world(world: World) -> None:
    """Declare every entry and install the `game_phase` listener. No update: it runs before the
    World starts (WICA allows `update()` only on a running World)."""
    world.register(CATEGORIES, list, serialize_fn=_serialize_categories)
    world.register(SELECTED_CATEGORY, str, serialize_fn=_serialize_selected_category)
    world.register(SECRET_ITEM, str, serialize_fn=_serialize_secret_item)
    # The one input: only it wakes the agent (the other wake is a Command's completion, WICA's own).
    world.register(
        PLAYER_UTTERANCE,
        str,
        serialize_fn=_serialize_player_utterance,
        triggers_llm_call=True,
        ttl=PLAYER_UTTERANCE_TTL,
    )
    world.register(GAME_PHASE, GamePhase, serialize_fn=_serialize_game_phase)

    # Internal: they derive the phase, drive playback and feed the reveal; never in the prompt.
    world.register(
        DRAWING_POINTS, list, serialize_fn=_serialize_internal, include_in_prompt=False
    )
    world.register(
        DRAWING_IMAGE,
        Image.Image,
        serialize_fn=_serialize_internal,
        include_in_prompt=False,
    )
    world.register(
        DRAWING_STATUS,
        DrawingStatus,
        serialize_fn=_serialize_internal,
        include_in_prompt=False,
    )
    world.register(
        GRACE_STATUS,
        GraceStatus,
        serialize_fn=_serialize_internal,
        include_in_prompt=False,
    )
    world.register(
        GRACE_ENDS_AT,
        datetime,
        serialize_fn=_serialize_internal,
        include_in_prompt=False,
    )
    world.register(
        ROUND_OUTCOME,
        RoundOutcome,
        serialize_fn=_serialize_internal,
        include_in_prompt=False,
    )

    def _recompute_phase(_entry: WorldEntry) -> None:
        # `game_phase` neither triggers the agent nor is a phase input: no wake, no loop.
        world.update(GAME_PHASE, current_phase(world))

    for key in PHASE_INPUTS:
        world.add_listener(key, _recompute_phase)


def seed_world(world: World, *, categories: Sequence[str]) -> None:
    """The initial values: the categories, and the phase (so it is never None). Runs after the
    World starts."""
    world.update(CATEGORIES, list(categories))
    world.update(GAME_PHASE, current_phase(world))
