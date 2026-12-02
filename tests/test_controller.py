"""One session, through the controller's public verbs and its snapshot (specs/session.md).

Whole rounds are played over a fake body, a fake recogniser, a fixed drawing and a reactive fake
host (tests/host.py), with WICA's real agent, World and Commands in between.
"""

from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Callable, Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from asr_engine.config import ASREngineConfig
from wica import OutputStream, TextPart
from wica.config import WicaConfig
from wica_interaction.computer.config import ComputerConfig
from wica_interaction.config import AppConfig
from wica_interaction.embodiment import InputEntry
from wica_interaction.reachy.config import ReachyConfig

from pictionagent import world as w
from pictionagent.config import GameConfig, PictionagentConfig
from pictionagent.controller import GameController
from pictionagent.conversation import HIDDEN, LinesView
from pictionagent.drawer import segments_of
from pictionagent.world import GamePhase, RoundOutcome
from tests.fakes import FakeASREngine, FakeAudioSource, FakeEmbodiment, FakeInput
from tests.host import Host, install
from tests.support import SQUARE, fixed_generate, wait_for

REPO = Path(__file__).resolve().parent.parent
ROUND_TIMEOUT = 10.0


def wica_config(**agent: Any) -> WicaConfig:
    return WicaConfig.from_dict(
        {
            "agent": {
                "provider": "fake",
                "model": "host",
                "system_prompt_file": str(REPO / "prompts" / "host.md"),
                **agent,
            }
        }
    )


def config(
    *,
    body: str = "none",
    asr: bool = False,
    game: GameConfig | None = None,
    wica: WicaConfig | None = None,
) -> PictionagentConfig:
    agent = wica or wica_config()
    asr_config = ASREngineConfig() if asr else None
    app = AppConfig(wica=agent, asr_engine=asr_config or ASREngineConfig())
    body_config: ComputerConfig | ReachyConfig | None = None
    if body == "reachy":
        body_config = ReachyConfig.__new__(ReachyConfig)
        body_config.app = app
    elif body == "computer":
        # The spoken computer: its voice's config is never read, the fake body is built instead.
        body_config = ComputerConfig.__new__(ComputerConfig)
        body_config.app = app
        body_config.tts_engine = object()  # type: ignore[assignment]
    return PictionagentConfig(
        wica=agent,
        game=game or GameConfig(segment_delay_ms=100, grace_seconds=1),
        asr=asr_config,
        body=body_config,
    )


class Session:
    """A controller under test, with its fakes, closed after the test."""

    def __init__(
        self,
        monkeypatch: pytest.MonkeyPatch,
        *,
        body: FakeEmbodiment | None = None,
        engine: FakeASREngine | None = None,
        asr_error: Exception | None = None,
        host: Host | None = None,
        kind: str = "reachy",
        **config_args: Any,
    ) -> None:
        self.host = host or Host()
        self.models = install(monkeypatch, self.host)
        self.body = body
        self.engine = engine
        self.mics: list[Any] = []

        # The body asked for; any other — the computer without a voice, built when no body is
        # given or when the robot cannot be entered — is a voiceless fake computer.
        self.computer: FakeEmbodiment | None = None

        def body_factory(config: Any) -> Any:
            asked = isinstance(config, ReachyConfig) or kind == "computer"
            if body is not None and asked:
                return body
            self.computer = FakeEmbodiment(display_name="computer", speaks=False)
            return self.computer

        def engine_factory(_config: ASREngineConfig, mic: Any) -> Any:
            self.mics.append(mic)
            if asr_error is not None:
                raise asr_error
            assert engine is not None
            return engine

        self.controller = GameController(
            config(
                body=kind if body is not None else "none",
                asr=engine is not None or asr_error is not None,
                **config_args,
            ),
            body_factory=body_factory,
            asr_engine_factory=engine_factory,
            generate=fixed_generate,
        )
        self.host.world = self.controller.world

    def round(self):
        return self.controller.snapshot().round

    def wait_phase(self, phase: GamePhase) -> None:
        wait_for(lambda: self.round().phase == phase, timeout=ROUND_TIMEOUT)

    def say(self, text: str) -> None:
        self.controller.submit_utterance(text)

    def persona(self) -> str:
        model = self.models[0]
        system = model.calls[0][0] if model.calls else None
        return str(system.content) if system is not None else ""


@pytest.fixture
def sessions(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[..., Session]]:
    built: list[Session] = []

    def make(**kwargs: Any) -> Session:
        session = Session(monkeypatch, **kwargs)
        built.append(session)
        return session

    yield make
    for session in built:
        session.controller.close()


def transcript_text(controller: GameController) -> str:
    assert controller.transcript is not None
    conversation = controller.transcript.snapshot().conversation
    return "\n".join(
        f"{m.get('metadata', {}).get('title', '')} {m.get('content', '')}"
        for m in conversation
    )


# --- Whole rounds ---------------------------------------------------------------------------------


def test_a_guessed_round(sessions: Callable[..., Session]) -> None:
    session = sessions(game=GameConfig(segment_delay_ms=300, grace_seconds=1))
    session.controller.start()

    session.say("Let's play!")
    session.wait_phase(GamePhase.DRAWING)
    wait_for(lambda: len(session.round().segments) >= 1, timeout=ROUND_TIMEOUT)
    assert session.round().reveal is None

    session.say("Is it a giraffe?")
    session.wait_phase(GamePhase.RESOLVED)

    view = session.round()
    assert view.outcome is RoundOutcome.GUESSED
    assert 1 <= len(view.segments) < len(SQUARE)
    assert list(view.segments) == segments_of(SQUARE)[: len(view.segments)]
    assert view.reveal is not None
    assert view.reveal.item == "giraffe"
    assert view.reveal.image is not None
    assert view.category == "Animals"
    assert "start_grace_period" not in session.host.moves


def test_a_revealed_round(sessions: Callable[..., Session]) -> None:
    session = sessions()
    session.controller.start()

    session.say("Let's play!")
    session.wait_phase(GamePhase.RESOLVED)

    view = session.round()
    assert view.outcome is RoundOutcome.REVEALED
    assert list(view.segments) == segments_of(SQUARE)
    assert session.host.moves == [
        "set_category",
        "prepare_drawing",
        "start_drawing",
        "start_grace_period",
        "end_round",
    ]
    assert view.reveal is not None and view.reveal.item == "giraffe"


def test_a_cancelled_round(sessions: Callable[..., Session]) -> None:
    session = sessions(game=GameConfig(segment_delay_ms=300, grace_seconds=1))
    session.controller.start()
    session.say("Let's play!")
    session.wait_phase(GamePhase.DRAWING)

    session.say("Please stop the game.")
    session.wait_phase(GamePhase.RESOLVED)

    assert session.round().outcome is RoundOutcome.CANCELLED
    assert session.round().reveal is not None


def test_a_second_round_starts_blank_with_the_category_kept(
    sessions: Callable[..., Session],
) -> None:
    session = sessions()
    session.controller.start()
    session.say("Let's play!")
    session.wait_phase(GamePhase.RESOLVED)
    session.host.item = "zebra"

    session.say("Let's play again!")

    wait_for(lambda: session.round().outcome is None, timeout=ROUND_TIMEOUT)
    view = session.round()
    assert view.reveal is None
    assert view.category == "Animals"
    # The phase entry lags a write by its listener: wait on the outcome of the second round.
    wait_for(lambda: session.round().outcome is not None, timeout=ROUND_TIMEOUT)
    reveal = session.round().reveal
    assert reveal is not None
    assert reveal.item == "zebra"


# --- The secret -----------------------------------------------------------------------------------


def test_the_secret_never_reaches_the_conversation_before_the_end(
    sessions: Callable[..., Session],
) -> None:
    session = sessions(game=GameConfig(segment_delay_ms=200, grace_seconds=1))
    seen: list[str] = []
    session.controller.start()

    session.say("Let's play!")
    session.wait_phase(GamePhase.DRAWING)
    # Read the conversation as often as the page would while the round runs.
    for _ in range(20):
        seen.append(transcript_text(session.controller))
        if session.round().outcome is not None:
            break
        asyncio.run(asyncio.sleep(0.05))

    assert all("giraffe" not in text for text in seen)
    assert HIDDEN in seen[-1]
    assert "prepare_drawing" in seen[-1]


# --- Without a body, and with one -----------------------------------------------------------------


def test_the_computer_without_a_voice_writes(sessions: Callable[..., Session]) -> None:
    session = sessions()
    session.controller.start()
    assert session.controller.body is session.computer

    session.say("hello")

    wait_for(lambda: bool(session.models[0].calls), timeout=ROUND_TIMEOUT)
    caps = session.controller.capabilities
    assert caps.body == "computer" and not caps.speaks_aloud and not caps.hears_speech
    persona = session.persona()
    assert "The players read you on their screen" in persona
    assert "The players type to you" in persona
    assert "Your body" not in persona
    assert "You are the host of a draw-and-guess game" in persona
    wait_for(lambda: "Animals it is!" in transcript_text(session.controller))


def test_the_last_lines_reach_the_snapshot(sessions: Callable[..., Session]) -> None:
    session = sessions()
    assert session.controller.snapshot().lines == LinesView()
    session.controller.start()

    session.say("hello")

    wait_for(
        lambda: session.controller.snapshot().lines.host == "Animals it is!",
        timeout=ROUND_TIMEOUT,
    )
    assert session.controller.snapshot().lines.player == "hello"


def wave(direction: str) -> str:
    """Wave at the players."""
    return f"waved {direction}"


def registered(session: Session) -> set[str]:
    """The names of the Commands the session's agent can issue."""
    wica = session.controller.wica
    assert wica is not None
    return set(wica.agent.commands)


async def play_emotion(name: str) -> str:
    """Play an emotion."""
    return f"OK — played the {name!r} emotion."


def test_a_body_that_plays_emotions_also_celebrates(
    sessions: Callable[..., Session],
) -> None:
    moving = sessions(body=FakeEmbodiment(commands=[wave, play_emotion]))
    assert {"wave", "play_emotion", "celebrate"} <= registered(moving)


def test_a_body_without_emotions_has_no_celebration(
    sessions: Callable[..., Session],
) -> None:
    waving = sessions(body=FakeEmbodiment(commands=[wave]))
    assert "celebrate" not in registered(waving)


def test_a_body_speaks_acts_and_perceives(sessions: Callable[..., Session]) -> None:
    users = FakeInput(
        [
            InputEntry(
                key="users_in_view",
                type=str,
                serialize_fn=lambda value, previous: [TextPart(f"In view: {value}")],
                ttl=timedelta(seconds=5),
                display_fn=lambda value: f"👀 {value}",
            )
        ]
    )
    body = FakeEmbodiment(
        commands=[wave],
        inputs=[users],
        prompt_addendum="\n\n## Your emotions\n\nYou can play: happy.",
    )
    session = sessions(body=body)

    assert body.events == ["enter"]
    assert not users.started  # built, not started
    session.controller.start()

    assert users.started
    caps = session.controller.capabilities
    assert (caps.body, caps.speaks_aloud, caps.acts, caps.perceives) == (
        "reachy",
        True,
        True,
        True,
    )
    session.say("Let's play!")
    wait_for(lambda: "Animals it is!" in body.said, timeout=ROUND_TIMEOUT)
    persona = session.persona()
    assert "You are a Reachy Mini" in persona
    # The body's addendum follows the body rules (WICA appends its own primer after the persona).
    assert persona.index("You are a Reachy Mini") < persona.index(
        "You can play: happy."
    )
    assert "wave" in {
        tool
        for tool in session.models[0]._tool_names or set()  # pyright: ignore[reportPrivateUsage]
    }

    # The input writes its own entry, and only that one.
    assert users.deliver is not None
    users.deliver("users_in_view", "user 1")
    users.deliver(w.SECRET_ITEM, "cheat")
    world = session.controller.world
    assert world is not None
    assert world.get("users_in_view") == "user 1"
    assert world.get(w.SECRET_ITEM) != "cheat"


# --- Speech ---------------------------------------------------------------------------------------


def test_a_closed_speech_segment_is_what_the_player_said(
    sessions: Callable[..., Session],
) -> None:
    engine = FakeASREngine()
    session = sessions(engine=engine)
    controller = session.controller
    controller.start()
    assert controller.capabilities.hears_speech
    assert engine.started
    # The computer supplies no mic: the one handed to the engine opens the device itself.
    assert [mic.wraps_a_source for mic in session.mics] == [False]
    loop = controller._loop  # pyright: ignore[reportPrivateUsage]

    asyncio.run_coroutine_threadsafe(engine.hear("let's pl", final=False), loop).result(
        2
    )
    assert controller.snapshot().speech is not None
    assert controller.snapshot().speech.partial_text == "let's pl"  # type: ignore[union-attr]
    world = controller.world
    assert world is not None
    assert world.get(w.PLAYER_UTTERANCE) is None

    asyncio.run_coroutine_threadsafe(engine.hear("Let's play!"), loop).result(2)

    wait_for(lambda: session.round().category == "Animals", timeout=ROUND_TIMEOUT)
    assert "written down by speech recognition" in session.persona()


def test_a_muted_microphone_feeds_the_recogniser_silence(
    sessions: Callable[..., Session],
) -> None:
    source = FakeAudioSource()
    session = sessions(body=FakeEmbodiment(mic=source), engine=FakeASREngine())
    controller = session.controller
    controller.start()
    loop = controller._loop  # pyright: ignore[reportPrivateUsage]
    (mic,) = session.mics
    assert mic.wraps_a_source

    async def hear(chunks: list[bytes]) -> list[bytes]:
        """What the recogniser reads when the body's mic produces *chunks*."""
        heard = mic.start()
        try:
            for chunk in chunks:
                source.feed(chunk)
            return [await heard.get() for _ in chunks]
        finally:
            mic.stop()

    def heard(chunks: list[bytes]) -> list[bytes]:
        return asyncio.run_coroutine_threadsafe(hear(chunks), loop).result(2)

    assert controller.snapshot().speech.muted is False  # type: ignore[union-attr]
    assert heard([b"\x01\x02\x03\x04"]) == [b"\x01\x02\x03\x04"]

    controller.set_muted(True)
    assert controller.snapshot().speech.muted is True  # type: ignore[union-attr]
    assert heard([b"\x01\x02\x03\x04", b"\x05\x06"]) == [bytes(4), bytes(2)]

    controller.set_muted(False)
    assert controller.snapshot().speech.muted is False  # type: ignore[union-attr]
    assert heard([b"\x07\x08"]) == [b"\x07\x08"]


def test_what_the_recogniser_closes_while_muted_is_still_delivered(
    sessions: Callable[..., Session],
) -> None:
    """The mute acts on the audio alone: the sentence the mute cut short reaches the host."""
    engine = FakeASREngine()
    session = sessions(engine=engine)
    controller = session.controller
    controller.start()
    controller.set_muted(True)
    loop = controller._loop  # pyright: ignore[reportPrivateUsage]

    asyncio.run_coroutine_threadsafe(engine.hear("Let's play!"), loop).result(2)

    wait_for(lambda: session.round().category == "Animals", timeout=ROUND_TIMEOUT)


def test_muting_without_speech_input_changes_nothing(
    sessions: Callable[..., Session],
) -> None:
    session = sessions()
    session.controller.start()

    session.controller.set_muted(True)

    assert session.controller.snapshot().speech is None
    session.say("Let's play!")
    wait_for(lambda: session.round().category == "Animals", timeout=ROUND_TIMEOUT)


def test_an_empty_typed_line_wakes_nobody(sessions: Callable[..., Session]) -> None:
    session = sessions()
    session.controller.start()

    session.say("   ")

    world = session.controller.world
    assert world is not None
    assert world.get(w.PLAYER_UTTERANCE) is None
    assert not session.models[0].calls


def test_input_before_start_is_dropped(sessions: Callable[..., Session]) -> None:
    session = sessions()

    session.say("Let's play!")
    session.controller.start()

    assert not session.models[0].calls
    assert session.round().phase is GamePhase.IDLE


# --- Degraded sessions ----------------------------------------------------------------------------


def test_a_robot_that_cannot_enter_leaves_the_computer(
    sessions: Callable[..., Session],
) -> None:
    body = FakeEmbodiment(
        display_name="Reachy Mini", enter_error=RuntimeError("no robot")
    )
    session = sessions(body=body)
    session.controller.start()

    assert "Reachy Mini: no robot" in session.controller.missing
    # The computer instead, without a voice: the game is played by typing.
    assert session.controller.capabilities.body == "computer"
    assert not session.controller.capabilities.speaks_aloud
    assert session.controller.body is session.computer
    session.say("Let's play!")
    session.wait_phase(GamePhase.RESOLVED)
    assert body.said == []


def test_a_body_degraded_part_is_listed(sessions: Callable[..., Session]) -> None:
    body = FakeEmbodiment(missing=["TTS: no key"])
    session = sessions(body=body)

    assert "TTS: no key" in session.controller.missing
    assert session.controller.body is body


def test_an_engine_that_cannot_be_built_leaves_typing(
    sessions: Callable[..., Session],
) -> None:
    session = sessions(asr_error=ValueError("no Deepgram key"))
    session.controller.start()

    assert "Speech recognition: no Deepgram key" in session.controller.missing
    assert not session.controller.capabilities.hears_speech
    assert session.controller.snapshot().speech is None
    session.say("Let's play!")
    wait_for(lambda: session.round().category == "Animals", timeout=ROUND_TIMEOUT)
    assert "The players type to you" in session.persona()


def test_an_agent_that_cannot_be_built_opens_with_no_game(
    sessions: Callable[..., Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("PICTIONAGENT_TEST_UNSET", raising=False)
    agent = wica_config(provider="anthropic", api_key_env="PICTIONAGENT_TEST_UNSET")
    session = sessions(wica=agent)
    session.controller.start()

    assert any(line.startswith("Agent:") for line in session.controller.missing)
    view = session.controller.snapshot()
    assert not view.running
    assert view.round.phase is GamePhase.IDLE
    session.say("Let's play!")  # nothing to deliver to, nothing raised


def test_an_unreadable_character_file_is_listed(
    sessions: Callable[..., Session],
) -> None:
    session = sessions(wica=wica_config(system_prompt_file="/nowhere/host.md"))

    # The character file's path, as the platform writes it (`C:\\nowhere\\host.md` on Windows).
    missing = session.controller.missing
    assert any("nowhere" in line and "host.md" in line for line in missing), missing
    assert session.controller.wica is None


def test_a_degraded_controller_carries_its_message() -> None:
    controller = GameController.degraded(
        "config file 'x.json': unknown section(s): 'vision'"
    )

    controller.start()
    controller.submit_utterance("hello")
    view = controller.snapshot()
    controller.close()
    controller.close()

    assert view.missing == ("config file 'x.json': unknown section(s): 'vision'",)
    assert not view.running
    assert controller.body_view() is None


def test_a_missing_drawing_token_is_listed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PICTIONAGENT_TEST_HF", raising=False)
    install(monkeypatch, Host())
    controller = GameController(
        config(game=GameConfig(hf_token_env="PICTIONAGENT_TEST_HF"))
    )
    try:
        assert any(
            "PICTIONAGENT_TEST_HF is not set" in line for line in controller.missing
        )
    finally:
        controller.close()


# --- Close ----------------------------------------------------------------------------------------


def test_close_ends_a_running_drawing_and_releases_everything(
    sessions: Callable[..., Session],
) -> None:
    users = FakeInput([])
    body = FakeEmbodiment(inputs=[users])
    engine = FakeASREngine()
    session = sessions(
        body=body,
        engine=engine,
        game=GameConfig(segment_delay_ms=2000, grace_seconds=1),
    )
    session.controller.start()
    session.say("Let's play!")
    session.wait_phase(GamePhase.DRAWING)

    session.controller.close()
    session.controller.close()

    assert users.stopped
    assert engine.stopped
    assert body.events == ["enter", "exit"]
    loop = session.controller._loop  # pyright: ignore[reportPrivateUsage]
    assert loop.is_closed()


def test_close_without_start(sessions: Callable[..., Session]) -> None:
    body = FakeEmbodiment()
    session = sessions(body=body, engine=FakeASREngine())

    session.controller.close()

    assert body.events == ["enter", "exit"]


def test_a_body_view_is_read_from_the_body(sessions: Callable[..., Session]) -> None:
    session = sessions(body=FakeEmbodiment(display_name="Reachy Mini"))

    view = session.controller.body_view()

    assert view is not None
    assert view.name == "Reachy Mini"
    assert view.view.status == "fake body status"


class StuckVoiceBody(FakeEmbodiment):
    """A body whose voice never finishes and ignores being cancelled, as a stuck audio playback
    does."""

    def __init__(self) -> None:
        super().__init__()
        self.speaking = threading.Event()

    async def say(self, text: OutputStream) -> str:
        """Your voice: spoken aloud to the players."""
        self.speaking.set()
        while True:
            try:
                await asyncio.sleep(3600)
            except asyncio.CancelledError:
                continue


def test_close_is_bounded_when_the_voice_is_stuck(
    sessions: Callable[..., Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    import pictionagent.controller as controller_module

    monkeypatch.setattr(controller_module, "_STEP_TIMEOUT_S", 0.5)
    body = StuckVoiceBody()
    session = sessions(body=body)
    session.controller.start()
    session.say("Let's play!")
    assert body.speaking.wait(ROUND_TIMEOUT)

    started = time.monotonic()
    session.controller.close()

    # WICA gives up on a Command that will not cancel after its own drain timeout (5 s); every
    # step after it is bounded by the controller.
    assert time.monotonic() - started < 12
    assert body.events == ["enter", "exit"]


def test_the_computers_own_addendum_is_left_out(
    sessions: Callable[..., Session],
) -> None:
    computer = FakeEmbodiment(
        display_name="computer",
        prompt_addendum="\n\n## Your replies are shown as text\n\nThe person talks out loud.",
    )
    session = sessions(body=computer, kind="computer")
    session.controller.start()
    session.say("hello")
    wait_for(lambda: bool(session.models[0].calls), timeout=ROUND_TIMEOUT)

    caps = session.controller.capabilities
    assert (caps.body, caps.speaks_aloud) == ("computer", True)
    assert "Your replies are shown as text" not in session.persona()
    assert "Your voice speaks it out loud" in session.persona()


def test_not_even_a_computer_still_plays_by_typing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install(monkeypatch, Host())

    def no_body(_config: Any) -> Any:
        return FakeEmbodiment(
            display_name="computer", enter_error=RuntimeError("no audio")
        )

    controller = GameController(config(), body_factory=no_body, generate=fixed_generate)
    try:
        assert controller.body is None
        assert controller.capabilities.body == "none"
        assert "computer: no audio" in controller.missing
        assert controller.wica is not None
        assert controller.wica.agent.output_command_name == "say"
    finally:
        controller.close()
