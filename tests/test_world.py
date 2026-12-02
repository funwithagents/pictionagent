"""The game's World (specs/world.md)."""

from __future__ import annotations

import asyncio
from datetime import timedelta

import pytest
from PIL import Image
from wica import TextPart, World

from pictionagent import world as w
from pictionagent.world import (
    DrawingStatus,
    GamePhase,
    GraceStatus,
    RoundOutcome,
    derive_phase,
    register_world,
    seed_world,
)
from tests.conftest import CATEGORIES
from tests.support import wait_for


def rendered(world: World, key: str) -> str:
    """How *key*'s current value reads in the prompt ("" when it is omitted)."""
    value = world.get(key)
    content = world.get_config(key).serialize_fn(value, None)
    return "".join(part.text for part in content if isinstance(part, TextPart))


# --- The derivation -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("category", "item", "drawing", "grace", "outcome", "phase"),
    [
        (None, None, None, None, None, GamePhase.IDLE),
        ("Animals", None, None, None, None, GamePhase.CHOOSING),
        (None, "cat", None, None, None, GamePhase.CHOOSING),
        ("Animals", "cat", DrawingStatus.GENERATING, None, None, GamePhase.CHOOSING),
        ("Animals", "cat", DrawingStatus.READY, None, None, GamePhase.CHOOSING),
        ("Animals", "cat", DrawingStatus.RUNNING, None, None, GamePhase.DRAWING),
        # The drawing finished: starting the grace clock is a move of the drawing phase.
        ("Animals", "cat", DrawingStatus.DONE, None, None, GamePhase.DRAWING),
        # A guess halted it: ending the round is a move of the drawing phase.
        ("Animals", "cat", DrawingStatus.STOPPED, None, None, GamePhase.DRAWING),
        (
            "Animals",
            "cat",
            DrawingStatus.DONE,
            GraceStatus.RUNNING,
            None,
            GamePhase.GRACE,
        ),
        (
            "Animals",
            "cat",
            DrawingStatus.DONE,
            GraceStatus.EXPIRED,
            None,
            GamePhase.GRACE,
        ),
        (
            "Animals",
            "cat",
            DrawingStatus.DONE,
            GraceStatus.CANCELLED,
            None,
            GamePhase.GRACE,
        ),
        (
            "Animals",
            "cat",
            DrawingStatus.STOPPED,
            None,
            RoundOutcome.GUESSED,
            GamePhase.RESOLVED,
        ),
        (
            "Animals",
            "cat",
            DrawingStatus.DONE,
            GraceStatus.EXPIRED,
            RoundOutcome.REVEALED,
            GamePhase.RESOLVED,
        ),
        (None, None, None, None, RoundOutcome.CANCELLED, GamePhase.RESOLVED),
    ],
)
def test_derive_phase(
    category: str | None,
    item: str | None,
    drawing: DrawingStatus | None,
    grace: GraceStatus | None,
    outcome: RoundOutcome | None,
    phase: GamePhase,
) -> None:
    assert derive_phase(category, item, drawing, grace, outcome) == phase


def test_the_phase_follows_the_round_state(world: World) -> None:
    assert world.get(w.GAME_PHASE) == GamePhase.IDLE

    world.update(w.SELECTED_CATEGORY, "Animals")
    wait_for(lambda: world.get(w.GAME_PHASE) == GamePhase.CHOOSING)

    world.update(w.DRAWING_STATUS, DrawingStatus.RUNNING)
    wait_for(lambda: world.get(w.GAME_PHASE) == GamePhase.DRAWING)

    world.update(w.GRACE_STATUS, GraceStatus.RUNNING)
    wait_for(lambda: world.get(w.GAME_PHASE) == GamePhase.GRACE)

    world.update(w.ROUND_OUTCOME, RoundOutcome.REVEALED)
    wait_for(lambda: world.get(w.GAME_PHASE) == GamePhase.RESOLVED)


def test_the_phase_reads_as_the_position_and_the_next_move(world: World) -> None:
    world.update(w.GRACE_STATUS, GraceStatus.RUNNING)
    wait_for(lambda: world.get(w.GAME_PHASE) == GamePhase.GRACE)

    line = rendered(world, w.GAME_PHASE)
    assert line.startswith("Phase: grace")
    assert "end_round" in line


# --- The input ------------------------------------------------------------------------------------


def test_only_the_player_utterance_wakes_the_agent(world: World) -> None:
    # The World is not a mapping: its keys are a list it returns.
    keys = world.keys()
    triggering = {key for key in keys if world.get_config(key).triggers_llm_call}

    assert triggering == {w.PLAYER_UTTERANCE}


def test_the_player_utterance_reads_as_said_and_is_omitted_when_unset(
    world: World,
) -> None:
    assert rendered(world, w.PLAYER_UTTERANCE) == ""

    world.update(w.PLAYER_UTTERANCE, "is it a cat?")

    assert rendered(world, w.PLAYER_UTTERANCE) == 'A player just said: "is it a cat?"'


def test_the_player_utterance_expires(
    loop: asyncio.AbstractEventLoop, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(w, "PLAYER_UTTERANCE_TTL", timedelta(milliseconds=50))
    game_world = World(loop)
    register_world(game_world)
    game_world.start()
    try:
        game_world.update(w.PLAYER_UTTERANCE, "is it a cat?")
        assert game_world.get(w.PLAYER_UTTERANCE) == "is it a cat?"

        wait_for(lambda: game_world.get(w.PLAYER_UTTERANCE) is None, timeout=1.0)
    finally:
        game_world.stop()


def test_the_utterance_lasts_two_seconds_in_the_game(world: World) -> None:
    assert world.get_config(w.PLAYER_UTTERANCE).ttl == timedelta(seconds=2)


# --- What the model sees --------------------------------------------------------------------------


def test_the_model_sees_the_curated_entries_only(world: World) -> None:
    keys = world.keys()
    shown = {key for key in keys if world.get_config(key).include_in_prompt}

    assert shown == {
        w.CATEGORIES,
        w.SELECTED_CATEGORY,
        w.SECRET_ITEM,
        w.PLAYER_UTTERANCE,
        w.GAME_PHASE,
    }


def test_the_shown_entries_read_as_the_spec_says(world: World) -> None:
    assert rendered(world, w.CATEGORIES) == (
        "The categories to choose from are: Animals, Monuments, Vehicles."
    )
    assert rendered(world, w.SELECTED_CATEGORY) == (
        "No category has been chosen for this round yet."
    )
    assert (
        rendered(world, w.SECRET_ITEM)
        == "You haven't chosen a secret item to draw yet."
    )

    world.update(w.SELECTED_CATEGORY, "Animals")
    world.update(w.SECRET_ITEM, "giraffe")

    assert (
        rendered(world, w.SELECTED_CATEGORY)
        == "The chosen category for this round is Animals."
    )
    assert '"giraffe"' in rendered(world, w.SECRET_ITEM)
    assert "Keep it secret" in rendered(world, w.SECRET_ITEM)


@pytest.mark.parametrize(
    ("key", "wrong"),
    [
        (w.DRAWING_STATUS, "generating"),
        (w.GRACE_STATUS, "running"),
        (w.ROUND_OUTCOME, "guessed"),
        (w.GAME_PHASE, "idle"),
    ],
)
def test_a_state_entry_refuses_a_value_outside_its_enum(
    world: World, key: str, wrong: str
) -> None:
    with pytest.raises((TypeError, ValueError)):
        world.update(key, wrong)


def test_the_drawing_payload_holds_points_and_an_image(world: World) -> None:
    image = Image.new("RGB", (4, 4), "red")

    world.update(w.DRAWING_POINTS, [(0.0, 0.0), (1.0, 1.0)])
    world.update(w.DRAWING_IMAGE, image)

    stored = world.get(w.DRAWING_IMAGE)
    assert isinstance(stored, Image.Image)
    assert stored.tobytes() == image.tobytes()
    assert world.get(w.DRAWING_POINTS) == [(0.0, 0.0), (1.0, 1.0)]


def test_seeding_sets_the_categories_and_the_idle_phase(world: World) -> None:
    assert world.get(w.CATEGORIES) == list(CATEGORIES)
    assert world.get(w.GAME_PHASE) == GamePhase.IDLE


def test_seeding_with_other_categories(loop: asyncio.AbstractEventLoop) -> None:
    game_world = World(loop)
    register_world(game_world)
    game_world.start()
    try:
        seed_world(game_world, categories=("Fruits",))

        assert game_world.get(w.CATEGORIES) == ["Fruits"]
    finally:
        game_world.stop()
