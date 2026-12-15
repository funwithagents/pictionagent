"""One session of the game, and the one object the page talks to (specs/session.md).

``GameController`` builds WICA Interaction's ``Session`` from a config: the body (and, on a robot
that cannot be entered, the computer instead), the capabilities the config activates, the agent,
then, on the robot, `celebrate`, the game as one more capability, the text voice when no
capability speaks, and the page's typed text. It exposes the session through a few synchronous verbs and one frozen snapshot. It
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
from typing import Any, Literal, cast

from wica import CommandExecution, Wica, World
from wica.contrib.gradio import ReactionLog, TranscriptLog
from wica_interaction import (
    Embodiment,
    EmbodimentView,
    Session,
    WicaInteractionConfig,
)
from wica_interaction.capabilities.hearing import HearingCapability, MutableMic
from wica_interaction.capabilities.page import PageCapability

from pictionagent.app.config import PictionagentConfig
from pictionagent.app.conversation import LastLines, LinesView, mask_secret, with_labels
from pictionagent.app.text_voice import text_voice
from pictionagent.capabilities.celebrate.capability import (
    CelebrateCapability,
    EmotionPlayer,
)
from pictionagent.capabilities.game.board import RoundView
from pictionagent.capabilities.game.capability import GameCapability
from pictionagent.capabilities.game.commands import (
    Generate,
    VoiceBusy,
)
from pictionagent.capabilities.game.config import GameConfig
from pictionagent.capabilities.game.drawer import Drawer
from pictionagent.capabilities.game.drawing_generator import generate_points
from pictionagent.capabilities.game.instructions import Setup

logger = logging.getLogger(__name__)

BodyKind = Literal["computer", "reachy", "none"]
# Constructs the body a WICA Interaction config describes (no I/O: the session enters it).
BodyFactory = Callable[[WicaInteractionConfig], Embodiment]


def build_body(interaction: WicaInteractionConfig) -> Embodiment:
    """The embodiment *interaction* describes, constructed through its class, which WICA
    Interaction found by name when the config was loaded: a computer's config needs no robot
    extra."""
    return interaction.embodiment()


def _kind(interaction: WicaInteractionConfig) -> BodyKind:
    """`computer` or `reachy`: the type of the body *interaction* describes."""
    kind = (
        interaction.body_type.type_name if interaction.body_type is not None else None
    )
    return "reachy" if kind == "reachy" else "computer"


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

        # 1 to 3. What the config describes, built by WICA Interaction: the body entered, its
        # capabilities and the config's built and added, the agent with the config's persona
        # (specs/session.md, "Build"). On a robot that cannot be entered, the computer instead,
        # without a voice, so the game stays playable by typing.
        interaction = config.wica_interaction
        session = Session.from_config(interaction, embodiment=body_factory(interaction))
        if session.embodiment is None and config.fallback is not None:
            why = list(session.missing)
            session.close()
            interaction = config.fallback
            session = Session.from_config(
                interaction, embodiment=body_factory(interaction)
            )
            session.missing[:0] = why
        self.session: Session | None = session
        self.missing = session.missing
        self.body: BodyKind = (
            _kind(interaction) if session.embodiment is not None else "none"
        )

        # 4. What the app adds on top, in the order of the prompt (specs/persona.md, "The
        # prompt"): on the robot `celebrate`, the text voice without a spoken one, the game, the
        # page.
        self._add_celebrate(session, interaction)
        spoken = session.output is not None
        if not spoken:
            session.add(text_voice())
        self.game: GameCapability | None = None
        self.world: World | None = session.wica.world if session.wica else None
        if self.world is not None:
            self.game = GameCapability(
                self.world,
                Drawer(delay_ms=self._game_config.segment_delay_ms),
                generate=generate if generate is not None else self._real_generate(),
                game=self._game_config,
                setup=Setup(
                    spoken=spoken,
                    hears_speech=session.find(HearingCapability) is not None,
                    robot=self.body == "reachy",
                    perceives=any(
                        a.capability.name == "people" for a in session.capabilities
                    ),
                ),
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

    def _add_celebrate(
        self, session: Session, interaction: WicaInteractionConfig
    ) -> None:
        """`celebrate` on the robot, over its bridge (specs/celebrate.md, "Who builds it"): only
        when the robot was entered and its `robot_control` added, which `celebrate` requires.
        Held by the body, so it leaves with it, then added to the session, its section named
        like the body's own."""
        body = session.embodiment
        moves = any(a.capability.name == "robot_control" for a in session.capabilities)
        if self.body != "reachy" or body is None or not moves:
            return
        # The robot's bridge, its public surface: read by name, so the app imports nothing of the
        # robot's package on a base install.
        bridge = getattr(body, "bridge", None)
        if bridge is None:
            return
        celebrate = CelebrateCapability(
            cast(EmotionPlayer, bridge), self._game_config.celebration_emotions
        )
        # Refused by a body of another type, or one already holding a `celebrate`: a banner line.
        try:
            body.add_capability(celebrate)
        except ValueError as exc:
            session.missing.append(f"celebrate: {exc}")
            return
        session.add(celebrate, section=f"{interaction.body.name}.{celebrate.name}")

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
