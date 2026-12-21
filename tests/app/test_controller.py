"""One session, through the controller's public verbs and its snapshot (specs/session.md).

Whole rounds are played over a fake body, a fake recogniser, a fixed drawing and a reactive fake
host (tests/host.py), with WICA Interaction's real session, WICA's real agent, World and Commands
in between.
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
from wica import OutputStream, TextPart, World
from wica.config import WicaConfig
from wica_interaction.capabilities.hearing import SPEECH_INPUT
from wica_interaction.capabilities.page import TYPED_INPUT
from wica_interaction.capability import InputEntry

from pictionagent.app.controller import GameController
from pictionagent.app.conversation import HIDDEN, LinesView
from pictionagent.capabilities.game import world as w
from pictionagent.capabilities.game.config import GameConfig
from pictionagent.capabilities.game.drawer import segments_of
from pictionagent.capabilities.game.world import GamePhase, RoundOutcome
from tests.fakes import (
    FAKE_SPEECH_SECTION,
    FakeASREngine,
    FakeAudioSource,
    FakeEmbodiment,
    FakeInput,
    body_type,
    game_config,
    hearing_over,
)
from tests.host import Host, install
from tests.support import SQUARE, fixed_generate, wait_for

REPO = Path(__file__).resolve().parents[2]
HOST_FILE = str(REPO / "prompts" / "host.md")
REACHY_FILE = str(REPO / "prompts" / "reachy.md")
ROUND_TIMEOUT = 10.0


def wica_config(**agent: Any) -> WicaConfig:
    return WicaConfig.from_dict(
        {"agent": {"provider": "fake", "model": "host", **agent}}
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
        robot: bool = True,
        wica: WicaConfig | None = None,
        persona_file: str | None = HOST_FILE,
        body_persona_file: str | None = None,
        game: GameConfig | None = None,
    ) -> None:
        self.host = host or Host()
        self.models = install(monkeypatch, self.host)
        self.body = body
        self.engine = engine
        self.mics: list[Any] = []

        # The body asked for; the computer (the fallback, or the only body when none is given) is
        # a voiceless fake computer.
        self.computer: FakeEmbodiment | None = None

        def body_factory(config: Any) -> Any:
            if body is not None and config.body.capabilities == body.capability_names:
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
            game_config(
                wica or wica_config(),
                body=body,
                robot=robot,
                hearing=(
                    hearing_over(engine_factory)
                    if engine is not None or asr_error is not None
                    else None
                ),
                persona_file=persona_file,
                body_persona_file=body_persona_file,
                game=game,
            ),
            body_factory=body_factory,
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
        # The model that was called: a robot that could not be entered left a first agent
        # behind, built and closed before the computer's.
        model = next((m for m in self.models if m.calls), self.models[0])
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


def registered(session: Session) -> set[str]:
    """The names of the Commands the session's agent can issue."""
    assert session.controller.session is not None
    wica = session.controller.session.wica
    assert wica is not None and wica.agent is not None
    return set(wica.agent.commands)


def run(session: Session, coro: Any) -> Any:
    return session.controller.run(coro, timeout=2)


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
        "draw_item",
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
    assert "draw_item" in seen[-1]


# --- Without a body, and with one -----------------------------------------------------------------


def test_the_computer_without_a_voice_writes(sessions: Callable[..., Session]) -> None:
    """The computer with nothing activated: the text voice speaks, typed lines are the way in,
    and the prompt reads the character, the text voice, the game, then the page."""
    session = sessions()
    session.controller.start()
    assert session.controller.body == "computer"
    assert not session.controller.hears_speech

    session.say("hello")

    wait_for(lambda: bool(session.models[0].calls), timeout=ROUND_TIMEOUT)
    persona = session.persona()
    markers = [
        "You are the host of a draw-and-guess game",
        "The players read you on their screen",
        "## How the game runs",
        "## Guesses typed",
        "## Typed text",
    ]
    positions = [persona.index(marker) for marker in markers]
    assert positions == sorted(positions)
    assert "Let yourself finish" not in persona
    assert "Your body in the game" not in persona
    assert "Guesses you hear" not in persona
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


async def play_emotion(name: str) -> str:
    """Play an emotion."""
    return f"OK — played the {name!r} emotion."


def robot(kind: str = "reachy", **kwargs: Any) -> FakeEmbodiment:
    """A fake robot of the type *kind*: the controller reads nothing of it but what it gives."""
    return body_type(kind)(**kwargs)  # type: ignore[return-value]


def people_input() -> FakeInput:
    return FakeInput(
        [
            InputEntry(
                key="people_in_view",
                type=str,
                serialize_fn=lambda value, previous: [TextPart(f"In view: {value}")],
                ttl=timedelta(seconds=5),
                display_fn=lambda value: f"👀 {value}",
            )
        ]
    )


def test_a_robot_speaks_acts_and_perceives(sessions: Callable[..., Session]) -> None:
    people = people_input()
    body = robot(commands=[wave, play_emotion], inputs=[people], follows=True)
    session = sessions(body=body, body_persona_file=REACHY_FILE)

    assert body.events == ["enter"]
    assert not people.started  # built, not started
    session.controller.start()

    assert people.started
    assert session.controller.body == "reachy"
    session.say("Let's play!")
    wait_for(lambda: "Animals it is!" in body.said, timeout=ROUND_TIMEOUT)
    persona = session.persona()
    # The character, then the body's part, then the body's voice, then the game's section.
    markers = [
        "You are the host of a draw-and-guess game",
        "You are a Reachy Mini",
        FAKE_SPEECH_SECTION,
        "## How the game runs",
        "## The players in front of you",
    ]
    positions = [persona.index(marker) for marker in markers]
    assert positions == sorted(positions)
    assert "## Let yourself finish" in persona
    assert "Following a person" in persona
    assert "The players read you on their screen" not in persona

    # The perception writes its own entry, and only that one.
    assert people.deliver is not None
    people.deliver("people_in_view", "person 1")
    people.deliver(w.SECRET_ITEM, "cheat")
    world = session.controller.world
    assert world is not None
    wait_for(lambda: world.get("people_in_view") == "person 1")
    assert world.get(w.SECRET_ITEM) != "cheat"


def test_a_robot_celebrates_with_its_own_command_as_its_part_teaches(
    sessions: Callable[..., Session],
) -> None:
    # The celebration is taught by the body's part of the persona: no Command of the app's
    # (specs/celebrate.md).
    session = sessions(
        body=robot(commands=[play_emotion]), body_persona_file=REACHY_FILE
    )
    session.controller.start()
    session.say("hello")
    wait_for(lambda: bool(session.models[0].calls), timeout=ROUND_TIMEOUT)

    assert "celebrate" not in registered(session)
    assert "play_emotion" in registered(session)
    persona = session.persona()
    assert "## Celebrating a right guess" in persona
    assert "celebrate with `play_emotion`" in persona


def test_any_robot_is_played_by_what_it_gives_not_by_its_type(
    sessions: Callable[..., Session],
) -> None:
    # A body type the app has never heard of: taught by its `people`, shown as a robot.
    body = robot("some-robot", inputs=[people_input()])
    session = sessions(body=body)
    session.controller.start()
    session.say("hello")
    wait_for(lambda: bool(session.models[0].calls), timeout=ROUND_TIMEOUT)

    assert session.controller.body == "some-robot"
    persona = session.persona()
    assert "## The players in front of you" in persona
    # Seeing people without following them: the following paragraph is left out.
    assert "Following a person" not in persona
    assert "You are a Reachy Mini" not in persona


def test_a_robot_without_its_part_is_never_told_to_celebrate(
    sessions: Callable[..., Session],
) -> None:
    session = sessions(body=robot(commands=[play_emotion]))
    session.controller.start()
    session.say("hello")
    wait_for(lambda: bool(session.models[0].calls), timeout=ROUND_TIMEOUT)

    persona = session.persona()
    assert "Celebrating a right guess" not in persona
    assert "You are a Reachy Mini" not in persona


# --- Speech ---------------------------------------------------------------------------------------


def test_a_closed_speech_segment_is_what_the_player_said(
    sessions: Callable[..., Session],
) -> None:
    engine = FakeASREngine()
    session = sessions(engine=engine)
    controller = session.controller
    controller.start()
    assert controller.hears_speech
    assert engine.started
    # The engine reads the body's microphone through the one mic the person can mute.
    assert len(session.mics) == 1

    run(session, engine.hear("let's pl", final=False))
    speech = controller.snapshot().speech
    assert speech is not None and speech.partial_text == "let's pl"
    world = controller.world
    assert world is not None
    assert world.get(SPEECH_INPUT) is None

    run(session, engine.hear("Let's play!"))

    wait_for(lambda: session.round().category == "Animals", timeout=ROUND_TIMEOUT)
    assert "written down by speech recognition" in session.persona()


def test_a_muted_microphone_feeds_the_recogniser_silence(
    sessions: Callable[..., Session],
) -> None:
    source = FakeAudioSource()
    session = sessions(body=FakeEmbodiment(mic=source), engine=FakeASREngine())
    controller = session.controller
    controller.start()
    (mic,) = session.mics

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
        return run(session, hear(chunks))

    def muted() -> bool:
        speech = controller.snapshot().speech
        assert speech is not None
        return speech.muted

    assert muted() is False
    assert heard([b"\x01\x02\x03\x04"]) == [b"\x01\x02\x03\x04"]

    controller.set_muted(True)
    assert muted() is True
    assert heard([b"\x01\x02\x03\x04", b"\x05\x06"]) == [bytes(4), bytes(2)]

    controller.set_muted(False)
    assert muted() is False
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

    run(session, engine.hear("Let's play!"))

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
    assert world.get(TYPED_INPUT) is None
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
    session = sessions(body=body, body_persona_file=REACHY_FILE)
    session.controller.start()

    assert "Reachy Mini: no robot" in session.controller.missing
    # The computer instead, without a voice: the game is played by typing.
    assert session.controller.body == "computer"
    assert session.computer is not None and session.computer.events == ["enter"]
    session.say("Let's play!")
    session.wait_phase(GamePhase.RESOLVED)
    assert body.said == []
    persona = session.persona()
    assert "The players read you on their screen" in persona
    # The robot's part of the persona went with it: the computer is not told it is a robot.
    assert "You are a Reachy Mini" not in persona


def test_a_robot_that_cannot_enter_keeps_hearing_on_the_computer(
    sessions: Callable[..., Session],
) -> None:
    body = FakeEmbodiment(enter_error=RuntimeError("no robot"))
    session = sessions(body=body, engine=FakeASREngine())

    assert session.controller.body == "computer"
    assert session.controller.hears_speech


def test_a_body_degraded_part_is_listed(sessions: Callable[..., Session]) -> None:
    body = FakeEmbodiment(missing=["TTS: no key"])
    session = sessions(body=body)

    assert "TTS: no key" in session.controller.missing
    assert session.controller.body == "reachy"


def test_an_engine_that_cannot_be_built_leaves_typing(
    sessions: Callable[..., Session],
) -> None:
    session = sessions(asr_error=ValueError("no Deepgram key"))
    session.controller.start()

    assert "hearing: no Deepgram key" in session.controller.missing
    assert not session.controller.hears_speech
    assert session.controller.snapshot().speech is None
    session.say("Let's play!")
    wait_for(lambda: session.round().category == "Animals", timeout=ROUND_TIMEOUT)
    assert "Guesses you hear" not in session.persona()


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
    assert session.controller.game is None
    session.say("Let's play!")  # nothing to deliver to, nothing raised


def test_an_unreadable_persona_file_is_listed(
    sessions: Callable[..., Session],
) -> None:
    session = sessions(persona_file="/nowhere/host.md")

    # The persona file's path, as the platform writes it (`C:\\nowhere\\host.md` on Windows).
    missing = session.controller.missing
    assert any("nowhere" in line and "host.md" in line for line in missing), missing
    assert session.controller.world is None


def test_a_degraded_controller_carries_its_message() -> None:
    controller = GameController.degraded(
        "config file 'x.json': unknown section(s): 'vision'"
    )

    controller.start()
    controller.submit_utterance("hello")
    controller.set_muted(True)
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
        game_config(
            wica_config(), game=GameConfig(hf_token_env="PICTIONAGENT_TEST_HF")
        ),
        body_factory=lambda _config: FakeEmbodiment(speaks=False),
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
    people = FakeInput([])
    body = FakeEmbodiment(inputs=[people])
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

    assert people.stopped
    assert engine.stopped
    assert body.events == ["enter", "exit"]
    assert session.controller.session is not None
    loop = session.controller.session.loop
    wait_for(lambda: not loop.is_running())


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
    import wica_interaction.session as session_module

    monkeypatch.setattr(session_module, "_SHUTDOWN_TIMEOUT_S", 0.5)
    body = StuckVoiceBody()
    session = sessions(body=body)
    session.controller.start()
    session.say("Let's play!")
    assert body.speaking.wait(ROUND_TIMEOUT)

    started = time.monotonic()
    session.controller.close()

    # WICA gives up on a Command that will not cancel after its own drain timeout (5 s); every
    # step after it is bounded by the session.
    assert time.monotonic() - started < 12
    assert body.events == ["enter", "exit"]


def test_the_spoken_computer_is_taught_to_let_itself_finish(
    sessions: Callable[..., Session],
) -> None:
    computer = FakeEmbodiment(display_name="computer")
    session = sessions(body=computer, robot=False)
    session.controller.start()
    session.say("hello")
    wait_for(lambda: bool(session.models[0].calls), timeout=ROUND_TIMEOUT)

    assert session.controller.body == "computer"
    persona = session.persona()
    assert FAKE_SPEECH_SECTION in persona
    assert "## Let yourself finish" in persona
    assert "The players read you on their screen" not in persona
    assert "Your body in the game" not in persona


def test_not_even_a_computer_still_plays_by_typing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install(monkeypatch, Host())

    def no_body(_config: Any) -> Any:
        return FakeEmbodiment(
            display_name="computer", enter_error=RuntimeError("no audio")
        )

    controller = GameController(
        game_config(wica_config()), body_factory=no_body, generate=fixed_generate
    )
    try:
        assert controller.body is None
        assert "computer: no audio" in controller.missing
        assert controller.session is not None
        wica = controller.session.wica
        assert wica is not None and wica.agent is not None
        assert wica.agent.output_command_name == "say"
    finally:
        controller.close()


# --- The voice the countdown waits for -------------------------------------------------------------


def test_the_voice_is_busy_while_a_call_of_the_output_command_runs(
    world: World,
) -> None:
    """What the countdown asks: a call of the output Command, as the agent names it, still
    `running` in the World. Another Command running, or the voice's call done, is not speaking."""
    from types import SimpleNamespace

    from wica import CommandExecution

    from pictionagent.app.controller import _voice_busy

    for key in ("agent:command:c1", "agent:command:c2"):
        world.register(key, CommandExecution, serialize_fn=lambda _v, _p: [])
    agent = SimpleNamespace(output_command_name="say")
    busy = _voice_busy(SimpleNamespace(agent=agent, world=world))  # pyright: ignore[reportArgumentType]

    assert not busy()  # registered, nothing written yet
    world.update(
        "agent:command:c1", CommandExecution(name="draw_item", args={}, state="running")
    )
    assert not busy()
    world.update(
        "agent:command:c2", CommandExecution(name="say", args={}, state="running")
    )
    assert busy()
    world.update(
        "agent:command:c2", CommandExecution(name="say", args={}, state="complete")
    )
    assert not busy()
    agent.output_command_name = None  # no voice at all
    world.update(
        "agent:command:c2", CommandExecution(name="say", args={}, state="running")
    )
    assert not busy()
