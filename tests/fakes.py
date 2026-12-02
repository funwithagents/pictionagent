"""Stand-ins for what the fast tier must not touch: a body (WICA Interaction's ``Embodiment``,
matched structurally) with no robot, speaker or microphone behind it."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from asr_engine.audio import AudioFormat, AudioSource
from wica import Command, OutputStream
from wica_interaction.embodiment import (
    EMPTY_UTTERANCE,
    Deliver,
    Embodiment,
    EmbodimentView,
    Input,
    InputEntry,
    Voice,
)
from wica_interaction.gesture_input import CameraFeed
from wica_interaction.latency import EffectStart


class FakeInput:
    """A body's perception: declares its entries, and records the ``deliver`` it was started with
    so a test can write through it."""

    def __init__(self, entries: Sequence[InputEntry]) -> None:
        self._entries = tuple(entries)
        self.deliver: Deliver | None = None
        self.started = False
        self.stopped = False

    @property
    def entries(self) -> Sequence[InputEntry]:
        return self._entries

    async def start(self, deliver: Deliver) -> None:
        self.deliver = deliver
        self.started = True

    async def stop(self) -> None:
        self.stopped = True


class FakeEmbodiment:
    """A body with every member settable, recording what it was asked to say and when it was
    entered and exited. ``enter`` raises ``enter_error`` when one is given."""

    def __init__(
        self,
        *,
        display_name: str = "fake body",
        commands: Sequence[Command | Callable[..., Any]] = (),
        inputs: Sequence[Input] = (),
        prompt_addendum: str = "",
        missing: Sequence[str] = (),
        mic: AudioSource | None = None,
        speaks: bool = True,
        enter_error: Exception | None = None,
    ) -> None:
        self.display_name = display_name
        self.missing: list[str] = []
        self._missing_on_enter = list(missing)
        self._commands = tuple(commands)
        self._inputs = tuple(inputs)
        self._addendum = prompt_addendum
        self._mic = mic
        self._speaks = speaks
        self._enter_error = enter_error
        self.said: list[str] = []
        self.events: list[str] = []

    async def enter(self) -> None:
        self.events.append("enter")
        if self._enter_error is not None:
            raise self._enter_error
        self.missing.extend(self._missing_on_enter)

    async def exit(self) -> None:
        self.events.append("exit")

    @property
    def voice(self) -> Voice | None:
        return self.say if self._speaks else None

    async def say(self, text: OutputStream) -> str:
        """Your voice: spoken aloud to the players."""
        words = await text.read()
        if not any(c.isalnum() for c in words):
            return EMPTY_UTTERANCE
        self.said.append(words)
        return "OK"

    @property
    def mic(self) -> AudioSource | None:
        return self._mic

    @property
    def mic_error(self) -> str | None:
        return None

    def camera(self, *, fps: float) -> CameraFeed:
        raise NotImplementedError("the fake body has no camera")

    def commands(self) -> Sequence[Command | Callable[..., Any]]:
        return self._commands

    def inputs(self) -> Sequence[Input]:
        return self._inputs

    @property
    def prompt_addendum(self) -> str:
        return self._addendum

    def effects(self) -> Mapping[str, EffectStart]:
        return {}

    def view(self) -> EmbodimentView:
        return EmbodimentView(status="fake body status")


def _conforms(body: FakeEmbodiment) -> Embodiment:
    """Type-checked by pyright: the fake must keep matching the protocol the controller uses."""
    return body


# --- Speech recognition ---------------------------------------------------------------------------


class FakeASREngine:
    """The slice of asr-engine's ``ASREngine`` the bridge and the controller touch. ``hear`` plays a
    closed segment through the bridge, as the engine does when someone finishes speaking."""

    def __init__(self, *, raise_on_start: str | None = None) -> None:
        self.on_speech_segment: Any = None
        self.audio_source: AudioSource | None = None
        self.dictating = False
        self.segmentation_mode = "utterance"
        self.vad_state = None
        self.started = False
        self.stopped = False
        self._raise_on_start = raise_on_start

    async def start(self) -> None:
        if self._raise_on_start is not None:
            raise RuntimeError(self._raise_on_start)
        self.started = True

    async def stop(self) -> None:
        self.started = False
        self.stopped = True

    def status(self) -> dict[str, Any]:
        return {"running": self.started}

    async def hear(self, transcript: str, *, final: bool = True) -> None:
        from asr_engine.segmenter import SpeechSegment

        await self.on_speech_segment(
            SpeechSegment(
                transcript=transcript,
                is_final=final,
                end_reason="utterance" if final else None,
            )
        )


class FakeAudioSource:
    """An asr-engine ``AudioSource`` a test feeds chunk by chunk, from the loop it was started
    on. It declares *audio_format* when given one."""

    def __init__(self, audio_format: AudioFormat | None = None) -> None:
        if audio_format is not None:
            self.audio_format = audio_format
        self.queue: asyncio.Queue[bytes] | None = None
        self.starts = 0
        self.stops = 0

    def start(self) -> asyncio.Queue[bytes]:
        self.starts += 1
        self.queue = asyncio.Queue()
        return self.queue

    def stop(self) -> None:
        self.stops += 1

    def feed(self, chunk: bytes) -> None:
        assert self.queue is not None, "the source was not started"
        self.queue.put_nowait(chunk)
