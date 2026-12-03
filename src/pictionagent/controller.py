"""One session of the game, and the one object the page talks to (specs/session.md).

``GameController`` builds a session from a config — the body, speech recognition, the persona, the
agent, the game's World and Commands, the drawing — on an event loop of its own, and exposes it
through a few synchronous verbs and one frozen snapshot. It contains no Gradio: the page reads
``snapshot()`` and ``body_view()``, mounts WICA's presenters it holds, and calls
``submit_utterance`` and ``set_muted``. The constructor builds and wires everything and starts nothing.

Every part that can fail on a missing key, extra or device is caught into ``missing``, one line
each, and the session goes on without it: the build never raises for those.

It is written against WICA Interaction's ``Embodiment`` protocol and uses its embodiments and its
ASR bridge, but none of its lifecycle code.
"""

from __future__ import annotations

import asyncio
import logging
import os
import threading
from collections.abc import Callable, Coroutine, Mapping
from dataclasses import dataclass, field, replace
from functools import partial
from typing import Any, Protocol

from asr_engine.config import ASREngineConfig
from wica import Command, Wica, World
from wica.config import ConfigError, WicaConfig, resolve_system_prompt
from wica.contrib.gradio import ReactionLog, TranscriptLog
from wica_interaction.asr_bridge import AsrBridge
from wica_interaction.computer.config import ComputerConfig
from wica_interaction.computer.embodiment import TextVoice
from wica_interaction.embodiment import Deliver, Embodiment, EmbodimentView, Input
from wica_interaction.mic import MutableMic
from wica_interaction.reachy.config import ReachyConfig
from wica_interaction.system import asr_config_for, listens_through

from pictionagent import world as w
from pictionagent.board import GameBoard, RoundView
from pictionagent.capabilities import Body, Capabilities, capabilities
from pictionagent.commands import (
    PLAY_EMOTION_COMMAND,
    Generate,
    announced_drawing,
    build_celebrate,
    build_commands,
)
from pictionagent.config import GameConfig, PictionagentConfig, voiceless_computer
from pictionagent.conversation import (
    LastLines,
    LinesView,
    mask_secret,
    with_body_labels,
)
from pictionagent.drawer import Drawer
from pictionagent.drawing_generator import generate_points
from pictionagent.persona import assemble_persona

logger = logging.getLogger(__name__)

# Each teardown step is bounded, so a hung provider or media session cannot wedge the close.
_STEP_TIMEOUT_S = 5.0

BodyConfig = ComputerConfig | ReachyConfig


class AsrEngineLike(Protocol):
    """The slice of asr-engine's ``ASREngine`` the bridge and the controller use."""

    on_speech_segment: Any

    async def start(self) -> None: ...

    async def stop(self) -> None: ...

    def status(self) -> dict[str, Any]: ...


BodyFactory = Callable[[BodyConfig], Embodiment]
AsrEngineFactory = Callable[[ASREngineConfig, MutableMic], AsrEngineLike]


def build_body(config: BodyConfig) -> Embodiment:
    """The embodiment for *config*. Each is imported only when used: the robot's needs its extra."""
    if isinstance(config, ReachyConfig):
        from wica_interaction.reachy.embodiment import ReachyEmbodiment

        return ReachyEmbodiment(config)
    from wica_interaction.computer.embodiment import ComputerEmbodiment

    return ComputerEmbodiment(config)


def build_asr_engine(config: ASREngineConfig, mic: MutableMic) -> AsrEngineLike:
    """The speech-recognition engine over WICA Interaction's *mic* (specs/session.md, "Muting the
    microphone"): the body's mic inside it, or, when the body supplies none, a capture of the
    configured input device that *mic* opens, at the format the engine would have opened it at."""
    from asr_engine.audio import AudioCapture, AudioFormat
    from asr_engine.engine import ASREngine

    if not listens_through(config, mic):
        # Not a microphone (a file): the engine reads it itself, and there is nothing to mute.
        return ASREngine(config)
    engine = ASREngine(asr_config_for(config, mic), audio_source=mic)
    if not mic.wraps_a_source:
        # Each field of `audio_source.audio_format` the config sets, else the module's. Known only
        # once the module is built, so a format that differs builds the engine again over a mic
        # declaring it, and the engine converts for the module as it would have.
        module = engine.module_audio_format
        asked = config.audio_source.audio_format
        device_format = AudioFormat(
            sample_rate=asked.sample_rate or module.sample_rate,
            channels=asked.channels or module.channels,
            encoding=asked.encoding or module.encoding,
        )
        device = config.audio_source.device
        mic.use(
            lambda: AudioCapture(device, asyncio.get_running_loop(), device_format),
            device_format,
        )
        if device_format != engine.audio_format:
            engine = ASREngine(asr_config_for(config, mic), audio_source=mic)
    mic.encoding = engine.audio_format.encoding
    return engine


def _kind(config: BodyConfig) -> Body:
    return "reachy" if isinstance(config, ReachyConfig) else "computer"


def _voiced(config: BodyConfig) -> bool:
    """Whether the body has a voice by its config: the robot always, the computer with `tts`."""
    return isinstance(config, ReachyConfig) or config.tts_engine is not None


# --- What the page reads -------------------------------------------------------------------------


@dataclass(frozen=True)
class SpeechView:
    """Speech recognition as the page shows it."""

    running: bool
    mic_error: str | None
    partial_text: str
    muted: bool = False


@dataclass(frozen=True)
class BodyView:
    """The body's camera frame (or ``None``) and its status line."""

    name: str
    view: EmbodimentView


@dataclass(frozen=True)
class GameView:
    """Everything the game page shows of the session, but WICA's own panels."""

    running: bool
    missing: tuple[str, ...]
    capabilities: Capabilities
    round: RoundView
    speech: SpeechView | None
    lines: LinesView = field(default_factory=LinesView)


# --- The controller ------------------------------------------------------------------------------


class GameController:
    """Owns one session: build in the constructor, then ``start()``, then ``close()``."""

    def __init__(
        self,
        config: PictionagentConfig,
        *,
        body_factory: BodyFactory = build_body,
        asr_engine_factory: AsrEngineFactory = build_asr_engine,
        generate: Generate | None = None,
    ) -> None:
        self.missing: list[str] = []
        self._game: GameConfig = config.game
        self._closed = False
        self._started = False

        # 1. The loop. WICA gives no access to a loop it creates, so the session owns one and hands
        # it over: the body's coroutines, the ASR engine and the agent share it.
        self._loop = asyncio.new_event_loop()
        self._loop_thread = threading.Thread(
            target=self._loop.run_forever, name="pictionagent-session", daemon=True
        )
        self._loop_thread.start()

        # 2. The body, entered on the loop: the robot, or the computer, spoken or not. A robot that
        # cannot be entered leaves the computer, without a voice, so the game is still played by
        # typing; only a computer that cannot be entered leaves no body at all.
        body_config: BodyConfig = config.body or voiceless_computer(
            config.wica, config.asr
        )
        self.body: Embodiment | None = self._enter(body_factory, body_config)
        if self.body is None and isinstance(body_config, ReachyConfig):
            body_config = voiceless_computer(config.wica, config.asr)
            self.body = self._enter(body_factory, body_config)
        kind = _kind(body_config)

        # 3. The ASR engine, before the persona: building it is where speech input can fail.
        # It reads the mic through the one the players can mute.
        self._engine: AsrEngineLike | None = None
        self._mic: MutableMic | None = None
        if config.asr is not None:
            mic = MutableMic(self.body.mic if self.body is not None else None)
            try:
                self._engine = asr_engine_factory(config.asr, mic)
                self._mic = mic
            except (ValueError, ImportError) as exc:
                self.missing.append(f"Speech recognition: {exc}")

        # 4. What came up.
        self.capabilities: Capabilities = capabilities(
            self.body,
            kind=kind,
            voiced=_voiced(body_config),
            speech_ready=self._engine is not None,
        )

        # 5-6. The persona, then the agent.
        self.wica: Wica | None = None
        try:
            self.wica = Wica.init(self._seeded(config.wica), loop=self._loop)
        except (ConfigError, ImportError) as exc:
            # ConfigError covers a missing key (MissingSecretError) and an unreadable character
            # file; ImportError a provider whose extra is not installed.
            self.missing.append(f"Agent: {exc}")

        # 7. The World: the game's entries, then the body's inputs.
        self.world: World | None = self.wica.world if self.wica is not None else None
        self._inputs: list[tuple[Input, Deliver]] = []
        labels: dict[str, Callable[[Any], str]] = {}
        if self.world is not None:
            w.register_world(self.world)
            if self.body is not None:
                for body_input in self.body.inputs():
                    registered = self._register_input(self.world, body_input)
                    if isinstance(registered, str):
                        self.missing.append(f"{self.body.display_name}: {registered}")
                        continue
                    self._inputs.append((body_input, registered))
                    for entry in body_input.entries:
                        if entry.display_fn is not None:
                            labels[entry.key] = entry.display_fn

        # 8. The drawing, and the board the page reads it through.
        self.drawer = Drawer(delay_ms=self._game.segment_delay_ms)
        self.board: GameBoard | None = (
            GameBoard(self.drawer, self.world) if self.world is not None else None
        )
        if generate is None:
            generate = self._real_generate()

        # 9. The ASR bridge, around the engine: its delivery needs the World.
        self.bridge: AsrBridge | None = None
        if self._engine is not None:
            body = self.body
            self.bridge = AsrBridge(
                self._engine,  # type: ignore[arg-type] - the slice of ASREngine it uses
                on_final_segment=self._deliver_utterance,
                mic_error=(lambda: body.mic_error) if body is not None else None,
            )

        # 10. WICA's presenters, the secret masked before they ever see a Command.
        self.transcript: TranscriptLog | None = None
        self.reactions: ReactionLog | None = None
        self.lines: LastLines | None = None
        if self.wica is not None:
            mask_secret(self.wica)
            hook = with_body_labels(labels)
            self.transcript = TranscriptLog(self.wica, hook)
            self.reactions = ReactionLog(self.wica, hook)
            self.lines = LastLines(self.wica)

            # 11. Wiring: the output, the game's Commands, the body's Commands.
            voice = self.body.voice if self.body is not None else None
            # With no body at all, WICA Interaction's text-only voice: the host still writes `<say>`.
            self.wica.set_output_command(
                voice if voice is not None else TextVoice().say
            )
            world = (
                self.wica.world
            )  # the same World as self.world, never None with an agent
            for command in build_commands(
                world,
                self.drawer,
                generate=generate,
                grace_seconds=self._game.grace_seconds,
            ):
                self.wica.register_command(command)
            if self.body is not None:
                for command in self.body.commands():
                    self.wica.register_command(command)
                    # A body that plays emotions also celebrates: one Command, the emotion
                    # picked for the host among the configured ones (specs/commands.md).
                    fn = command.callable if isinstance(command, Command) else command
                    name = (
                        command.name
                        if isinstance(command, Command)
                        else getattr(command, "__name__", "")
                    )
                    if name == PLAY_EMOTION_COMMAND and fn is not None:
                        self.wica.register_command(
                            build_celebrate(fn, self._game.celebration_emotions)
                        )
            # The host always speaks before the drawing starts (specs/commands.md).
            self.wica.add_response_guard(announced_drawing(), name="announced_drawing")

    @classmethod
    def degraded(cls, message: str) -> GameController:
        """A controller with no session, carrying *message* for the banner (a config that could
        not be loaded)."""
        controller = cls.__new__(cls)
        controller.missing = [message]
        controller._game = GameConfig()
        controller._closed = False
        controller._started = False
        controller._loop = None  # type: ignore[assignment]
        controller._loop_thread = None  # type: ignore[assignment]
        controller.body = None
        controller._engine = None
        controller._mic = None
        controller.capabilities = Capabilities()
        controller.wica = None
        controller.world = None
        controller._inputs = []
        controller.drawer = Drawer()
        controller.board = None
        controller.bridge = None
        controller.transcript = None
        controller.reactions = None
        controller.lines = None
        return controller

    # --- Build helpers ----------------------------------------------------------------------------

    def _enter(
        self, body_factory: BodyFactory, config: BodyConfig
    ) -> Embodiment | None:
        """The body for *config*, entered on the loop; ``None``, with the reason in ``missing``,
        when it cannot be."""
        body = body_factory(config)
        try:
            self._run(body.enter(), timeout=None)
        except Exception as exc:  # noqa: BLE001 - a body that cannot enter is a banner line
            self.missing.append(f"{body.display_name}: {exc}")
            return None
        self.missing.extend(body.missing)
        return body

    def _run(self, coro: Coroutine[Any, Any, Any], *, timeout: float | None) -> Any:
        return asyncio.run_coroutine_threadsafe(coro, self._loop).result(timeout)

    def _seeded(self, config: WicaConfig) -> WicaConfig:
        """*config* with the assembled persona as its inline system prompt."""
        character = resolve_system_prompt(config.agent)
        persona = assemble_persona(
            character,
            self.capabilities,
            grace_seconds=self._game.grace_seconds,
            # The robot's addendum only: the computer's says how its replies reach the person,
            # which the speaking and hearing fragments own (specs/persona.md).
            body_addendum=(
                self.body.prompt_addendum
                if self.body is not None and self.capabilities.body == "reachy"
                else ""
            ),
        )
        return replace(
            config,
            agent=replace(config.agent, system_prompt=persona, system_prompt_file=None),
        )

    def _real_generate(self) -> Generate:
        token = os.environ.get(self._game.hf_token_env)
        if not token:
            self.missing.append(
                f"Drawing: {self._game.hf_token_env} is not set — no drawing can be generated "
                "until it is."
            )
        return partial(generate_points, hf_token=token, n_points=self._game.n_points)

    def _register_input(self, world: World, body_input: Input) -> Deliver | str:
        """Register *body_input*'s entries and build its ``deliver``, which writes only those keys
        and only while the agent runs; or, when the World refuses one, why."""
        done: list[str] = []
        try:
            for entry in body_input.entries:
                world.register(
                    entry.key,
                    entry.type,
                    serialize_fn=entry.serialize_fn,
                    triggers_llm_call=entry.triggers_llm_call,
                    trigger_condition_fn=entry.trigger_condition_fn,
                    ttl=entry.ttl,
                )
                done.append(entry.key)
        except ValueError as exc:
            for key in done:
                world.unregister(key)
            return str(exc)
        keys = frozenset(done)

        def deliver(key: str, value: Any) -> None:
            if key not in keys:
                logger.warning(
                    "an input delivered %r, which it did not declare; dropped", key
                )
                return
            if self.running:
                world.update(key, value)

        return deliver

    def _deliver_utterance(self, text: str) -> None:
        """A closed speech segment, delivered as said — an empty one included."""
        if self.running and self.world is not None:
            self.world.update(w.PLAYER_UTTERANCE, text)

    # --- Verbs ------------------------------------------------------------------------------------

    @property
    def running(self) -> bool:
        return self.wica is not None and self.wica.is_running

    def start(self) -> None:
        """Start the agent, seed the World, then start speech and the body's inputs. Nothing
        starts without an agent."""
        if self.wica is None or self.world is None or self._started or self._closed:
            return
        self._started = True
        self.wica.start()
        w.seed_world(self.world, categories=self._game.categories)
        if self.bridge is not None:
            try:
                self._run(self.bridge.start(), timeout=_STEP_TIMEOUT_S)
            except Exception as exc:
                logger.exception("speech recognition failed to start")
                self.missing.append(f"Speech recognition: {exc}")
        for body_input, deliver in self._inputs:
            try:
                self._run(body_input.start(deliver), timeout=_STEP_TIMEOUT_S)
            except Exception:
                logger.exception("a body input failed to start")

    def submit_utterance(self, text: str) -> None:
        """A typed line: stripped, ignored when empty, dropped while the agent is not running."""
        text = text.strip()
        if text:
            self._deliver_utterance(text)

    def set_muted(self, muted: bool) -> None:
        """Mute or unmute the microphone: while muted the recogniser is fed silence, so nothing
        said reaches the host. Nothing to do without speech input."""
        if self._mic is not None:
            self._mic.muted = muted

    def close(self) -> None:
        """Tear the session down; each step isolated and bounded. Safe twice, and on a
        controller never started or degraded."""
        if self._closed:
            return
        self._closed = True
        if self._loop is None:
            return
        if self.wica is not None:
            try:
                # Stops the agent first, which cancels its running Commands (a drawing, a countdown).
                self.wica.close()
            except Exception:
                logger.exception("closing the agent failed")
        for body_input, _deliver in self._inputs:
            self._step(body_input.stop(), "input.stop")
        if self.bridge is not None and self._started:
            self._step(self.bridge.stop(), "asr.stop")
        if self.body is not None:
            self._step(self.body.exit(), "body.exit")
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._loop_thread.join(_STEP_TIMEOUT_S)
        if not self._loop_thread.is_alive():
            self._loop.close()

    def _step(self, coro: Coroutine[Any, Any, Any], name: str) -> None:
        future = asyncio.run_coroutine_threadsafe(coro, self._loop)
        try:
            future.result(_STEP_TIMEOUT_S)
        except Exception:
            future.cancel()
            logger.exception("teardown step %r failed", name)

    # --- Views ------------------------------------------------------------------------------------

    def snapshot(self) -> GameView:
        speech: SpeechView | None = None
        if self.bridge is not None:
            status: Mapping[str, Any] = self.bridge.status()
            speech = SpeechView(
                running=bool(status.get("running")),
                mic_error=status.get("capture_error"),
                partial_text=self.bridge.display_text,
                muted=self._mic is not None and self._mic.muted,
            )
        return GameView(
            running=self.running,
            missing=tuple(self.missing),
            capabilities=self.capabilities,
            round=self.board.snapshot() if self.board is not None else RoundView(),
            speech=speech,
            lines=self.lines.snapshot() if self.lines is not None else LinesView(),
        )

    def body_view(self) -> BodyView | None:
        if self.body is None:
            return None
        try:
            view = self.body.view()
        except Exception:
            logger.exception("the body's view failed")
            view = EmbodimentView()
        return BodyView(name=self.body.display_name, view=view)
