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


USERS = FakeInput(
    [
        InputEntry(
            key="users_in_view",
            type=str,
            serialize_fn=lambda value, previous: [TextPart(str(value))],
            ttl=timedelta(seconds=1),
        )
    ]
)


def test_no_body_is_read_and_does_nothing_of_its_own() -> None:
    assert capabilities(None, kind="none", speech_ready=False) == Capabilities(
        body="none",
        speaks_aloud=False,
        hears_speech=False,
        acts=False,
        perceives=False,
    )


def test_a_body_that_failed_to_enter_counts_as_none() -> None:
    caps = capabilities(None, kind="reachy", speech_ready=True)

    assert caps.body == "none"
    assert not caps.speaks_aloud
    assert caps.hears_speech


def test_an_entered_body_speaks_aloud_with_its_kind() -> None:
    caps = capabilities(FakeEmbodiment(), kind="computer", speech_ready=False)

    assert caps.body == "computer"
    assert caps.speaks_aloud
    assert not caps.acts
    assert not caps.perceives


def test_acting_and_perceiving_follow_what_the_body_returns() -> None:
    acting = capabilities(
        FakeEmbodiment(commands=[wave]), kind="reachy", speech_ready=True
    )
    perceiving = capabilities(
        FakeEmbodiment(inputs=[USERS]), kind="reachy", speech_ready=True
    )

    assert (acting.acts, acting.perceives) == (True, False)
    assert (perceiving.acts, perceiving.perceives) == (False, True)


def test_hearing_follows_the_engine_whatever_the_body() -> None:
    for body in (None, FakeEmbodiment()):
        assert capabilities(body, kind="computer", speech_ready=True).hears_speech
        assert not capabilities(body, kind="computer", speech_ready=False).hears_speech
