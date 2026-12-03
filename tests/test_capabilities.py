"""What a session can do (specs/capabilities.md)."""

from __future__ import annotations

from datetime import timedelta

from wica import TextPart
from wica_interaction.embodiment import InputEntry

from pictionagent.capabilities import Capabilities, capabilities
from tests.fakes import FakeEmbodiment, FakeInput


def wave(direction: str) -> str:
    """Wave a hand."""
    return "OK"


PEOPLE = FakeInput(
    [
        InputEntry(
            key="people_in_view",
            type=str,
            serialize_fn=lambda value, previous: [TextPart(str(value))],
            ttl=timedelta(seconds=1),
        )
    ]
)


def test_the_computer_without_a_voice_writes() -> None:
    caps = capabilities(
        FakeEmbodiment(speaks=False), kind="computer", voiced=False, speech_ready=False
    )

    assert caps == Capabilities(
        body="computer",
        speaks_aloud=False,
        hears_speech=False,
        acts=False,
        perceives=False,
    )


def test_the_computer_with_a_voice_speaks_aloud() -> None:
    caps = capabilities(
        FakeEmbodiment(), kind="computer", voiced=True, speech_ready=False
    )

    assert caps.body == "computer"
    assert caps.speaks_aloud
    assert not caps.acts
    assert not caps.perceives


def test_no_body_at_all_is_read_and_does_nothing_of_its_own() -> None:
    caps = capabilities(None, kind="computer", voiced=True, speech_ready=True)

    assert caps == Capabilities(body="none", hears_speech=True)


def test_acting_and_perceiving_follow_what_the_body_returns() -> None:
    acting = capabilities(
        FakeEmbodiment(commands=[wave]), kind="reachy", voiced=True, speech_ready=True
    )
    perceiving = capabilities(
        FakeEmbodiment(inputs=[PEOPLE]), kind="reachy", voiced=True, speech_ready=True
    )

    assert (acting.acts, acting.perceives) == (True, False)
    assert (perceiving.acts, perceiving.perceives) == (False, True)


def test_hearing_follows_the_engine_whatever_the_body() -> None:
    for body in (None, FakeEmbodiment()):
        assert capabilities(
            body, kind="computer", voiced=False, speech_ready=True
        ).hears_speech
        assert not capabilities(
            body, kind="computer", voiced=False, speech_ready=False
        ).hears_speech
