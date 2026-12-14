"""One session of the game, and the one object the page talks to (specs/session.md).

``GameController`` builds WICA Interaction's ``Session`` from a config: the body (and, on a robot
that cannot be entered, the computer instead), the capabilities the config activates, the agent,
then the game as one more capability, the text voice when no capability speaks, and the page's
typed text. It exposes the session through a few synchronous verbs and one frozen snapshot. It
contains no Gradio: the page reads ``snapshot()`` and ``body_view()``, mounts WICA's presenters it
holds, and calls ``submit_utterance`` and ``set_muted``. The constructor builds and wires
everything and starts nothing.

Every part that can fail on a missing key, extra or device is one line of ``missing``, and the
session goes on without it: the build never raises for those.
"""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from functools import partial
from typing import Any, Literal

from wica import Command, CommandExecution, Wica, World
from wica.config import ConfigError
from wica.contrib.gradio import ReactionLog, TranscriptLog
from wica_interaction.capabilities.hearing import HearingCapability
from wica_interaction.capabilities.page import PageCapability, TextVoice
from wica_interaction.capability import BuildContext, Capability
from wica_interaction.computer.config import ComputerConfig
from wica_interaction.config import WicaInteractionConfig, body_named, import_body
from wica_interaction.embodiment import Embodiment, EmbodimentView
from wica_interaction.mic import MutableMic
from wica_interaction.reachy.config import ReachyConfig
from wica_interaction.session import Session

from pictionagent.board import RoundView
from pictionagent.capability import GameCapability
from pictionagent.commands import (
    PLAY_EMOTION_COMMAND,
    Generate,
    PlayEmotion,
    VoiceBusy,
)
from pictionagent.config import GameConfig, PictionagentConfig
from pictionagent.conversation import LastLines, LinesView, mask_secret, with_labels
from pictionagent.drawer import Drawer
from pictionagent.drawing_generator import generate_points
from pictionagent.persona import Setup, text_voice_instructions

logger = logging.getLogger(__name__)

BodyConfig = ComputerConfig | ReachyConfig
BodyKind = Literal["computer", "reachy", "none"]
BodyFactory = Callable[[BodyConfig], Embodiment]

TEXT_VOICE = "text_voice"


def build_body(config: BodyConfig) -> Embodiment:
    """The embodiment *config* describes, constructed (no I/O: the session enters it). Its package
    is imported only now, so a computer's config needs no robot extra."""
    body = body_named(config.body)
    assert body is not None  # a body config's class names a declared body
    module = import_body(body, body.embodiment_module)
    return getattr(module, body.embodiment_class)(config)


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
        generate: Generate | None = None,
    ) -> None:
        self._game_config: GameConfig = config.game
        self.session: Session | None = Session()
        session = self.session
        self.missing = session.missing

        # 1. The body; on a robot that cannot be entered, the computer instead, without a voice,
        # so the game stays playable by typing (specs/session.md, "Build").
        interaction = config.wica_interaction
        self.body: BodyKind = "none"
        _prepare(interaction)
        if session.enter(body_factory(interaction.body)):
            self.body = interaction.body.body
        elif config.fallback is not None:
            interaction = config.fallback
            _prepare(interaction)
            if session.enter(body_factory(interaction.body)):
                self.body = interaction.body.body

        # 2. The capabilities the config activates, built over the entered body.
        built = self._build_capabilities(interaction)

        # 3. The agent.
        try:
            persona = _read_persona(interaction.persona_file)
        except ConfigError as exc:
            self.missing.append(f"Agent: {exc}")
        else:
            session.init_agent(interaction.wica, persona=persona)

        # 4. Each added, in the order of the prompt (specs/persona.md, "The prompt"): the body's,
        # the definitions, the text voice without a spoken one, the game, the page.
        for section, capability in built:
            session.add(capability, section=section)
        spoken = session.output is not None
        if not spoken:
            session.add(
                Capability(
                    TEXT_VOICE,
                    "Write the host's lines for the players to read on the page",
                    output=TextVoice().say,
                    instructions=text_voice_instructions(),
                )
            )
        self.game: GameCapability | None = None
        self.world: World | None = session.wica.world if session.wica else None
        if self.world is not None:
            play_emotion = _play_emotion(session)
            self.game = GameCapability(
                self.world,
                Drawer(delay_ms=self._game_config.segment_delay_ms),
                generate=generate if generate is not None else self._real_generate(),
                game=self._game_config,
                setup=Setup(
                    spoken=spoken,
                    hears_speech=session.find(HearingCapability) is not None,
                    robot=self.body == "reachy",
                    acts=play_emotion is not None,
                    perceives=any(
                        a.capability.name == "people" for a in session.capabilities
                    ),
                ),
                play_emotion=play_emotion,
                voice_busy=(
                    _voice_busy(session.wica)
                    if spoken and session.wica is not None
                    else None
                ),
            )
            session.add(self.game)
        self._page: PageCapability | None = PageCapability(has_output=True)
        session.add(self._page)
        self._hearing = session.find(HearingCapability)
        # Whether `hearing` was added: the page draws its speech panel and mute button.
        self.hears_speech = self._hearing is not None

        # 5. WICA's presenters, the secret masked before they ever see a Command.
        self.transcript: TranscriptLog | None = None
        self.reactions: ReactionLog | None = None
        self.lines: LastLines | None = None
        if session.wica is not None:
            mask_secret(session.wica)
            hook = with_labels(session.entry_labels)
            self.transcript = TranscriptLog(session.wica, hook)
            self.reactions = ReactionLog(session.wica, hook)
            self.lines = LastLines(session.wica)

    @classmethod
    def degraded(cls, message: str) -> GameController:
        """A controller with no session, carrying *message* for the banner (a config that could
        not be loaded)."""
        controller = cls.__new__(cls)
        controller._game_config = GameConfig()
        controller.session = None
        controller.missing = [message]
        controller.body = "none"
        controller.game = None
        controller.world = None
        controller._page = None
        controller._hearing = None
        controller.hears_speech = False
        controller.transcript = None
        controller.reactions = None
        controller.lines = None
        return controller

    # --- Build helpers ----------------------------------------------------------------------------

    def _build_capabilities(
        self, interaction: WicaInteractionConfig
    ) -> list[tuple[str, Capability]]:
        """The capabilities *interaction* activates, each with the name of its prompt section: the
        body's, from what it provides, then each definition through its class's
        ``from_definition``. Without a body, none: they are built over it."""
        session = self.session
        assert session is not None
        body = session.embodiment
        if body is None:
            return []
        provided = {c.name: c for c in body.capabilities()}
        # A body capability the body did not provide degraded inside it: its line is in `missing`.
        built: list[tuple[str, Capability]] = [
            (f"{interaction.body.name}.{name}", provided[name])
            for name in interaction.body.capabilities
            if name in provided
        ]
        context = BuildContext(
            embodiment=body,
            loop=session.loop,
            latency=None,
            base_dir=interaction.base_dir,
        )
        for definition in interaction.capabilities:
            try:
                built.append(
                    (
                        definition.name,
                        definition.type.from_definition(
                            definition.name, definition.settings, context
                        ),
                    )
                )
            except Exception as exc:  # noqa: BLE001 - a capability degrades alone
                self.missing.append(f"{definition.name}: {exc}")
        return built

    def _real_generate(self) -> Generate:
        token = os.environ.get(self._game_config.hf_token_env)
        if not token:
            self.missing.append(
                f"Drawing: {self._game_config.hf_token_env} is not set — no drawing can be "
                "generated until it is."
            )
        return partial(
            generate_points, hf_token=token, n_points=self._game_config.n_points
        )

    # --- Verbs ------------------------------------------------------------------------------------

    @property
    def running(self) -> bool:
        session = self.session
        return (
            session is not None and session.wica is not None and session.wica.is_running
        )

    def start(self) -> None:
        """Start the agent, then each capability's producer (the game's, `hearing`'s…)."""
        if self.session is not None:
            self.session.start()

    def submit_utterance(self, text: str) -> None:
        """A typed line: stripped, ignored when empty, dropped while the agent is not running."""
        if self._page is not None:
            self._page.submit(text)

    def set_muted(self, muted: bool) -> None:
        """Mute or unmute the microphone: while muted the recogniser is fed silence, so nothing
        said reaches the host. Nothing to do without a mic to mute."""
        mic = self._mic
        if mic is not None:
            mic.muted = muted

    @property
    def _mic(self) -> MutableMic | None:
        return self._hearing.mic if self._hearing is not None else None

    def close(self) -> None:
        """Tear the session down; each step isolated and bounded. Safe twice, and on a
        controller never started or degraded."""
        if self.session is not None:
            self.session.close()

    def run(self, coro: Any, *, timeout: float | None = None) -> Any:
        """Run *coro* on the session's loop and wait for it (for the tests' fakes)."""
        assert self.session is not None
        return asyncio.run_coroutine_threadsafe(coro, self.session.loop).result(timeout)

    # --- Views ------------------------------------------------------------------------------------

    def snapshot(self) -> GameView:
        speech: SpeechView | None = None
        if self._hearing is not None:
            bridge = self._hearing.bridge
            status: Mapping[str, Any] = bridge.status()
            mic = self._mic
            speech = SpeechView(
                running=bool(status.get("running")),
                mic_error=status.get("capture_error"),
                partial_text=bridge.display_text,
                muted=mic is not None and mic.muted,
            )
        return GameView(
            running=self.running,
            missing=tuple(self.missing),
            round=self.game.board.snapshot() if self.game is not None else RoundView(),
            speech=speech,
            lines=self.lines.snapshot() if self.lines is not None else LinesView(),
        )

    def body_view(self) -> BodyView | None:
        body = self.session.embodiment if self.session is not None else None
        if body is None:
            return None
        try:
            view = body.view()
        except Exception:
            logger.exception("the body's view failed")
            view = EmbodimentView()
        return BodyView(name=body.display_name, view=view)


def _prepare(interaction: WicaInteractionConfig) -> None:
    """What each activated definition needs on this thread before its body is entered (the hand
    models' imports, for one): its class's ``prepare``."""
    for definition in interaction.capabilities:
        definition.type.prepare(definition.settings)


def _read_persona(path: str | None) -> str:
    """The persona file's text, ``""`` without one; an unreadable file is a ``ConfigError``."""
    if path is None:
        return ""
    try:
        with open(path, encoding="utf-8") as file:
            return file.read()
    except OSError as exc:
        raise ConfigError(f"could not read persona file {path}: {exc}") from exc


# Where WICA records each Command call: one World entry per call, its state `running` until done.
_COMMAND_KEY_PREFIX = "agent:command:"


def _voice_busy(wica: Wica) -> VoiceBusy:
    """Whether the host's voice is still speaking: a call of the output Command, named as the
    agent names it now, still `running` in the World."""

    def busy() -> bool:
        name = wica.agent.output_command_name
        if name is None:
            return False
        world = wica.world
        keys = world.keys()  # World is not a mapping: its registered keys, a snapshot
        for key in keys:
            if not key.startswith(_COMMAND_KEY_PREFIX):
                continue
            try:
                call = world.get(key)
            except KeyError:  # registered, not yet written
                continue
            if (
                isinstance(call, CommandExecution)
                and call.name == name
                and call.state == "running"
            ):
                return True
        return False

    return busy


def _play_emotion(session: Session) -> PlayEmotion | None:
    """The body's own `play_emotion`, when one of the added capabilities offers it: found by
    name, so the game imports nothing of the robot's package (specs/capability.md, "The
    celebration")."""
    for added in session.capabilities:
        for command in added.capability.commands:
            fn = command.callable if isinstance(command, Command) else command
            name = (
                command.name
                if isinstance(command, Command)
                else getattr(command, "__name__", "")
            )
            if name == PLAY_EMOTION_COMMAND and fn is not None:
                return fn
    return None
