"""The microphone the players can mute (specs/session.md, "Muting the microphone")."""

from __future__ import annotations

import asyncio

import pytest
from asr_engine.audio import AudioFormat

from pictionagent.mic import MutableMic
from tests.fakes import FakeAudioSource

SPEECH = b"\x01\x02\x03\x04\x05\x06"


async def heard(source: FakeAudioSource, queue: asyncio.Queue[bytes], chunk: bytes):
    """What comes out of the mic when its source produces *chunk*."""
    source.feed(chunk)
    return await asyncio.wait_for(queue.get(), 1)


def test_an_unmuted_mic_passes_each_chunk_through() -> None:
    async def scenario() -> None:
        source = FakeAudioSource()
        mic = MutableMic(source)
        queue = mic.start()

        assert await heard(source, queue, SPEECH) == SPEECH
        assert await heard(source, queue, b"\x07\x08") == b"\x07\x08"
        mic.stop()

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("encoding", "silent_byte"), [("linear16", b"\x00"), ("mulaw", b"\xff")]
)
def test_a_muted_mic_gives_silence_of_the_same_length_until_unmuted(
    encoding: str, silent_byte: bytes
) -> None:
    async def scenario() -> None:
        source = FakeAudioSource(AudioFormat(encoding=encoding))
        mic = MutableMic(source)
        queue = mic.start()

        mic.muted = True
        assert await heard(source, queue, SPEECH) == silent_byte * len(SPEECH)
        assert await heard(source, queue, b"\x07\x08") == silent_byte * 2

        mic.muted = False
        assert await heard(source, queue, SPEECH) == SPEECH
        mic.stop()

    asyncio.run(scenario())


def test_a_source_declaring_no_format_is_silenced_in_the_engines_encoding() -> None:
    async def scenario() -> None:
        source = FakeAudioSource()
        mic = MutableMic(source)
        mic.encoding = "mulaw"
        mic.muted = True
        queue = mic.start()

        assert await heard(source, queue, SPEECH) == b"\xff" * len(SPEECH)
        mic.stop()

    asyncio.run(scenario())


def test_the_wrapped_sources_format_is_the_mics() -> None:
    declared = AudioFormat(sample_rate=8000, encoding="mulaw")

    assert MutableMic(FakeAudioSource(declared)).audio_format == declared
    # Nothing declared: the engine takes its own format, as for any such source.
    assert MutableMic(FakeAudioSource()).audio_format is None
    assert MutableMic().audio_format is None


def test_a_stopped_mic_stops_its_source_and_feeds_again_once_restarted() -> None:
    async def scenario() -> None:
        source = FakeAudioSource()
        mic = MutableMic(source)
        first = mic.start()
        mic.stop()
        assert source.stops == 1

        second = mic.start()

        assert second is not first
        assert await heard(source, second, SPEECH) == SPEECH
        assert first.empty()
        mic.stop()

    asyncio.run(scenario())


def test_a_mic_built_over_no_source_opens_one_at_each_start() -> None:
    async def scenario() -> None:
        opened: list[FakeAudioSource] = []

        def open_source() -> FakeAudioSource:
            opened.append(FakeAudioSource())
            return opened[-1]

        mic = MutableMic()
        assert not mic.wraps_a_source
        mic.use(open_source)

        queue = mic.start()
        mic.muted = True
        assert await heard(opened[0], queue, SPEECH) == bytes(len(SPEECH))
        mic.stop()
        assert opened[0].stops == 1

        queue = mic.start()
        assert len(opened) == 2
        mic.stop()

    asyncio.run(scenario())


def test_a_mic_with_nothing_to_open_says_so() -> None:
    async def scenario() -> None:
        with pytest.raises(ValueError, match="no source"):
            MutableMic().start()

    asyncio.run(scenario())
