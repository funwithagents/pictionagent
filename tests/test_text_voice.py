"""The voice used when no body speaks (specs/session.md, "The text voice")."""

from __future__ import annotations

import asyncio

import pytest
from wica import OutputStream
from wica_interaction.embodiment import EMPTY_UTTERANCE

from pictionagent.text_voice import say


def speak(*pieces: str) -> str:
    """What `say` answers for a tag written as *pieces*, delivered while it reads."""

    async def run() -> str:
        stream = OutputStream()
        reading = asyncio.create_task(say(stream))
        for piece in pieces:
            await asyncio.sleep(0)
            stream.push(piece)
        stream.close()
        return await reading

    return asyncio.run(run())


def test_words_are_taken_once_the_tag_ends() -> None:
    assert speak("Ready? ", "Here comes ", "the first line!") == "OK"


@pytest.mark.parametrize("pieces", [(), ("",), ("   ", "\n"), ("...", " !")])
def test_a_tag_with_nothing_to_say_is_refused_like_a_spoken_voice(
    pieces: tuple[str, ...],
) -> None:
    assert speak(*pieces) == EMPTY_UTTERANCE


def test_it_teaches_the_model_where_its_words_go() -> None:
    assert say.__doc__ == "Your words: shown to the players on the screen."
