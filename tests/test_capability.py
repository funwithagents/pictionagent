"""The game as a WICA Interaction capability (specs/capability.md): added to a real `Session` over
WICA's fake model, with no body."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from wica import TextPart
from wica.config import WicaConfig
from wica_interaction.session import Session

from pictionagent import world as w
from pictionagent.capability import GameCapability
from pictionagent.config import GameConfig
from pictionagent.drawer import Drawer
from pictionagent.persona import Setup
from pictionagent.world import GamePhase
from tests.support import fixed_generate, wait_for


async def play_emotion(name: str) -> str:
    """Play an emotion."""
    return f"OK — played {name}."


@pytest.fixture
def session() -> Iterator[Session]:
    built = Session()
    assert built.init_agent(
        WicaConfig.from_dict(
            {
                "agent": {
                    "provider": "fake",
                    "model": "scripted",
                    "model_kwargs": {"delay_s": 0, "script": [{"text": "<noop/>"}]},
                }
            }
        )
    )
    yield built
    built.close()


def game(session: Session, **kwargs: object) -> GameCapability:
    assert session.wica is not None
    capability = GameCapability(
        session.wica.world,
        Drawer(delay_ms=0),
        generate=fixed_generate,
        game=GameConfig(categories=("Fruits", "Tools"), grace_seconds=9),
        setup=kwargs.pop("setup", Setup()),  # type: ignore[arg-type]
        **kwargs,  # type: ignore[arg-type]
    )
    assert session.add(capability), session.missing
    return capability


def test_its_entries_are_registered_the_internal_ones_out_of_the_prompt(
    session: Session,
) -> None:
    game(session)
    assert session.wica is not None
    world = session.wica.world
    keys = world.keys()  # the World is not a mapping: its keys are a list it returns

    shown = {key for key in keys if world.get_config(key).include_in_prompt}
    hidden = {key for key in keys if not world.get_config(key).include_in_prompt}
    assert shown == {w.CATEGORIES, w.SELECTED_CATEGORY, w.SECRET_ITEM, w.GAME_PHASE}
    assert {w.DRAWING_POINTS, w.DRAWING_IMAGE, w.ROUND_OUTCOME} <= hidden
    assert not any(world.get_config(key).triggers_llm_call for key in keys)


def test_starting_seeds_the_world_and_a_write_rederives_the_phase(
    session: Session,
) -> None:
    game(session)
    assert session.wica is not None
    world = session.wica.world
    session.start()

    assert world.get(w.CATEGORIES) == ["Fruits", "Tools"]
    assert world.get(w.GAME_PHASE) is GamePhase.IDLE
    prompt = "".join(
        part.text for part in world.render_full_prompt() if isinstance(part, TextPart)
    )
    assert "Fruits, Tools" in prompt
    assert "Phase: idle" in prompt

    world.update(w.SELECTED_CATEGORY, "Fruits")

    wait_for(lambda: world.get(w.GAME_PHASE) is GamePhase.CHOOSING)


def test_it_celebrates_only_with_a_play_emotion(session: Session) -> None:
    with_emotions = game(
        session,
        setup=Setup(spoken=True, robot=True, acts=True),
        play_emotion=play_emotion,
    )
    names = {getattr(c, "__name__", "") for c in with_emotions.commands}
    assert {"draw_item", "end_round", "celebrate"} <= names
    assert "`celebrate`" in with_emotions.instructions


def test_without_a_play_emotion_there_is_no_celebration(session: Session) -> None:
    still = game(session)
    names = {getattr(c, "__name__", "") for c in still.commands}
    assert "celebrate" not in names
    assert "celebrate" not in still.instructions


def test_its_section_is_in_the_prompt_and_the_board_follows_the_round(
    session: Session,
) -> None:
    capability = game(session, setup=Setup(hears_speech=True))
    assert session.wica is not None
    assert "pictionagent" in session.wica.prompt_sections
    assert "written down by speech recognition" in capability.instructions
    session.start()
    before = capability.board.snapshot().version

    session.wica.world.update(w.SELECTED_CATEGORY, "Tools")

    # The listener bumps the version a moment after the write: the page redraws for it.
    wait_for(lambda: capability.board.snapshot().version > before)
    assert capability.board.snapshot().category == "Tools"
