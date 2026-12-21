"""Stand-ins for what the fast tier must not touch: a body (a WICA Interaction ``Embodiment``,
providing its capabilities as ``Capability`` objects and a fake microphone device) with no robot,
speaker or microphone behind it, and a config naming it."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from asr_engine.audio import AudioFormat, AudioSource
from asr_engine.config import ASREngineConfig
from wica import Command, OutputStream
from wica.config import WicaConfig
from wica_interaction import (
    Capability,
    Device,
    Embodiment,
    EmbodimentView,
    InputEntry,
    MicrophoneDevice,
    WicaInteractionConfig,
)
from wica_interaction.capabilities.hearing import HearingCapability
from wica_interaction.capability import Deliver
from wica_interaction.config import BodyDefinition, CapabilityDefinition
from wica_interaction.voice import EMPTY_UTTERANCE

from pictionagent.app.config import PictionagentConfig
from pictionagent.capabilities.game.config import GameConfig

# The section a fake body's voice adds to the prompt.
FAKE_SPEECH_SECTION = (
    "## How you speak\n\nYour voice speaks your `<say>` lines out loud."
)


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


class FakeMicrophoneDevice(MicrophoneDevice):
    """A microphone device over a source a test feeds; ``None`` gives one that is never fed."""

    def __init__(self, source: AudioSource | None = None) -> None:
        self._source = source if source is not None else _SilentSource()

    def source(self, preferred: AudioFormat) -> AudioSource:
        return self._source


class _SilentSource:
    """An audio source nothing ever comes out of."""

    def start(self) -> asyncio.Queue[bytes]:
        return asyncio.Queue()

    def stop(self) -> None:
        pass


class FakeEmbodiment(Embodiment):
    """A body with every member settable, recording what it was asked to say and when it was
    entered and exited. Its `microphone` slot holds a fake device over *mic*. It provides, as
    WICA Interaction capabilities: `speech` (its `say`) when it *speaks*, `robot_control` with its
    *commands*, `people` with its first *input*, and `tracking` when it *follows*. ``enter`` raises
    ``enter_error`` when one is given."""

    def __init__(
        self,
        *,
        display_name: str = "fake body",
        commands: Sequence[Command | Callable[..., Any]] = (),
        inputs: Sequence[FakeInput] = (),
        missing: Sequence[str] = (),
        mic: AudioSource | None = None,
        speaks: bool = True,
        follows: bool = False,
        enter_error: Exception | None = None,
    ) -> None:
        super().__init__(display_name)
        self._missing_on_enter = list(missing)
        self._commands = tuple(commands)
        self._inputs = tuple(inputs)
        self._speaks = speaks
        self._follows = follows
        self._enter_error = enter_error
        self.said: list[str] = []
        self.events: list[str] = []
        self.add_device("microphone", FakeMicrophoneDevice(mic))

    @property
    def capability_names(self) -> tuple[str, ...]:
        """The names of the capabilities it provides, in the order a config activates them."""
        names: list[str] = []
        if self._speaks:
            names.append("speech")
        if self._commands:
            names.append("robot_control")
        if self._inputs:
            names.append("people")
        if self._follows:
            names.append("tracking")
        return tuple(names)

    async def connect(self) -> None:
        self.events.append("enter")
        if self._enter_error is not None:
            raise self._enter_error
        self.missing.extend(self._missing_on_enter)

    async def disconnect(self) -> None:
        self.events.append("exit")

    def capabilities(self) -> Sequence[Capability]:
        provided: list[Capability] = []
        # What was added to it, after its own (as the base class orders).
        added = list(super().capabilities())
        if self._speaks:
            provided.append(
                Capability(
                    "speech", "Speak", output=self.say, instructions=FAKE_SPEECH_SECTION
                )
            )
        if self._commands:
            provided.append(Capability("robot_control", "Act", commands=self._commands))
        if self._inputs:
            people = self._inputs[0]
            provided.append(
                Capability(
                    "people", "See people", entries=people.entries, producer=people
                )
            )
        if self._follows:
            provided.append(Capability("tracking", "Follow a person"))
        return provided + added

    async def say(self, text: OutputStream) -> str:
        """Your voice: spoken aloud to the players."""
        words = await text.read()
        if not any(c.isalnum() for c in words):
            return EMPTY_UTTERANCE
        self.said.append(words)
        return "OK"

    def view(self) -> EmbodimentView:
        return EmbodimentView(status="fake body status")


def body_type(kind: str) -> type[Embodiment]:
    """A body class of the type name *kind* (`computer`, `reachy`), which is all the controller
    reads of it: the tests hand the bodies in, so it is never constructed through a config."""

    class Typed(FakeEmbodiment):
        type_name = kind

        @classmethod
        def parse(
            cls, name: str, config: Any, *, devices: Any, capabilities: Any, path: str
        ) -> Any:
            return config

        @classmethod
        def from_config(cls, config: Any) -> Typed:
            return cls(display_name=kind)

    return Typed


# --- A config naming the fakes --------------------------------------------------------------------


@dataclass(frozen=True)
class FakeBodyConfig:
    """A stand-in for a body's config: its name, its kind, the capabilities of its catalogue the
    config activates, and the slots it fills."""

    name: str
    body: str
    capabilities: tuple[str, ...] = ()
    slots: Mapping[str, type[Device]] = field(
        default_factory=lambda: {"microphone": MicrophoneDevice}
    )
    unavailable: Mapping[str, str] = field(default_factory=dict)


def hearing_over(
    engine_factory: Callable[[ASREngineConfig, Any], Any],
) -> type[HearingCapability]:
    """The `hearing` type with its recognizer built by *engine_factory*: a subclass whose
    constructor hands it to the real one, so the real `from_definition` runs."""

    class FakeHearing(HearingCapability):
        def __init__(self, engine_config: ASREngineConfig, **kwargs: Any) -> None:
            super().__init__(engine_config, engine_factory=engine_factory, **kwargs)

    return FakeHearing


def interaction(
    wica: WicaConfig,
    *,
    body: FakeBodyConfig,
    hearing: type[HearingCapability] | None = None,
    persona_file: str | None = None,
    body_persona_file: str | None = None,
) -> WicaInteractionConfig:
    """A WICA Interaction config over a fake body, with `hearing` activated, of the type given
    (its engine config is never read: the type's recognizer is a fake, `hearing_over`). With
    *body_persona_file*, the body's definition names its part of the persona."""
    definitions = (
        (CapabilityDefinition("hearing", hearing, ASREngineConfig()),)
        if hearing is not None
        else ()
    )
    kind = body_type(body.body)
    bodies: dict[str, BodyDefinition] = {}
    if body_persona_file is not None:
        bodies[body.name] = BodyDefinition(
            name=body.name,
            type=kind,
            config=body,
            persona_file=body_persona_file,
            capabilities=definitions,
        )
    return WicaInteractionConfig(
        wica=wica,
        body=body,
        capabilities=definitions,
        base_dir=".",
        persona_file=persona_file,
        body_type=kind,
        bodies=bodies,
        start=body.name if bodies else None,
    )


def game_config(
    wica: WicaConfig,
    *,
    body: FakeEmbodiment | None = None,
    robot: bool = True,
    hearing: type[HearingCapability] | None = None,
    persona_file: str | None = None,
    body_persona_file: str | None = None,
    game: GameConfig | None = None,
) -> PictionagentConfig:
    """The app's config over the fakes: *body*'s capabilities activated, on the robot (with the
    computer as its fallback, which has no part of the persona) or on the computer; without
    *body*, the computer with nothing activated. *body_persona_file* is the main body's part."""
    computer = FakeBodyConfig("computer", "computer")
    if body is None:
        main = computer
    else:
        # A robot's type is the body's own (`reachy` for a plain fake body).
        kind = (type(body).type_name or "reachy") if robot else "computer"
        main = FakeBodyConfig(kind, kind, body.capability_names)
    fallback = (
        interaction(wica, body=computer, hearing=hearing, persona_file=persona_file)
        if main.body != "computer"
        else None
    )
    return PictionagentConfig(
        game=game or GameConfig(segment_delay_ms=100, grace_seconds=1),
        wica_interaction=interaction(
            wica,
            body=main,
            hearing=hearing,
            persona_file=persona_file,
            body_persona_file=body_persona_file,
        ),
        fallback=fallback,
    )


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
