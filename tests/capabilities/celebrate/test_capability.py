"""`celebrate`, a capability bound to the robot (specs/celebrate.md): over a fake player, and added
to a real `Session` over WICA's fake model."""

from __future__ import annotations

import asyncio
import inspect
from collections.abc import Iterator

import pytest
from wica.config import WicaConfig
from wica_interaction.capability import Capability
from wica_interaction.session import Session

from pictionagent.capabilities.celebrate.capability import CelebrateCapability


class Player:
    """The robot's bridge as `celebrate` sees it: plays the names it knows, raises on the others,
    as the bridge does."""

    def __init__(self, *known: str, why: str = "unknown emotion") -> None:
        self.known = set(known)
        self.why = why
        self.played: list[str] = []

    async def play_emotion(self, name: str) -> None:
        if name not in self.known:
            raise RuntimeError(f"{self.why} {name!r}")
        self.played.append(name)


def celebrate(player: Player, emotions: list[str]) -> str:
    return asyncio.run(CelebrateCapability(player, emotions).celebrate())


def test_it_plays_one_of_the_configured_emotions() -> None:
    player = Player("success1", "proud3", "sad1")

    assert celebrate(player, ["success1", "proud3"]) == "OK — celebrated."

    assert len(player.played) == 1
    assert player.played[0] in {"success1", "proud3"}


def test_it_never_plays_the_same_emotion_twice_in_a_row() -> None:
    player = Player("success1", "proud3")
    capability = CelebrateCapability(player, ["success1", "proud3"])

    for _ in range(20):
        asyncio.run(capability.celebrate())

    assert all(a != b for a, b in zip(player.played, player.played[1:], strict=False))
    assert set(player.played) == {"success1", "proud3"}


def test_it_skips_an_emotion_the_robot_refuses() -> None:
    player = Player("proud3")
    capability = CelebrateCapability(player, ["nope1", "nope2", "proud3"])

    for _ in range(5):
        assert asyncio.run(capability.celebrate()) == "OK — celebrated."

    assert player.played == ["proud3"] * 5


def test_when_nothing_plays_the_reply_says_why_and_nothing_raises() -> None:
    reply = celebrate(Player(why="the motors are off for"), ["nope1"])

    assert reply.startswith("celebrate failed")
    assert "the motors are off" in reply


def test_its_command_takes_no_argument_so_the_host_picks_nothing() -> None:
    capability = CelebrateCapability(Player("success1"), ["success1"])
    (command,) = capability.commands

    assert getattr(command, "__name__", "") == "celebrate"
    assert list(inspect.signature(command).parameters) == []  # type: ignore[arg-type]
    assert command.__doc__


def test_it_needs_at_least_one_emotion() -> None:
    with pytest.raises(ValueError, match="at least one emotion"):
        CelebrateCapability(Player(), [])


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


def test_without_robot_control_the_session_refuses_it(session: Session) -> None:
    assert not session.add(CelebrateCapability(Player("success1"), ["success1"]))

    assert "celebrate: needs robot_control" in session.missing


def test_with_robot_control_its_section_is_in_the_prompt(session: Session) -> None:
    assert session.add(Capability("robot_control", "The robot's emotions and motors"))

    assert session.add(CelebrateCapability(Player("success1"), ["success1"]))

    assert session.wica is not None
    section = session.wica.prompt_sections["celebrate"]
    assert "`celebrate`" in str(section)
    assert "`play_emotion`" in str(section)


def test_its_section_teaches_the_robot_s_emotions_in_the_game() -> None:
    section = CelebrateCapability(Player("success1"), ["success1"]).instructions

    assert "Celebrate every right guess" in section
    assert "you always call `celebrate`, before you say a word about it" in section
    assert "stop what is running and call `celebrate`, without a word" in section
    assert "once it has completed: say the guess is right" in section
    assert "Never answer an ordinary wrong guess with one" in section
    assert "never speak and play an emotion in the same turn" in section
    # How the host speaks and leaves a note is WICA's primer's to teach.
    assert "<say>" not in section and "<next>" not in section
