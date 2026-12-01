"""What a session can do (specs/capabilities.md).

One small frozen record, computed once per session from what actually came up — the body that was
entered, the speech-recognition engine that was built — not from what the config asked for. It is
the only way the config's optional sections reach the rest of the app: the persona and the page
read it, and the game (World, Commands, drawing) never does.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from wica_interaction.embodiment import Embodiment

Body = Literal["none", "computer", "reachy"]


@dataclass(frozen=True)
class Capabilities:
    """Which body the host has, whether it is heard or read, whether the players are heard or
    type, and whether its body acts and perceives."""

    body: Body = "none"
    speaks_aloud: bool = False
    hears_speech: bool = False
    acts: bool = False
    perceives: bool = False


def capabilities(
    body: Embodiment | None, *, kind: Body, voiced: bool, speech_ready: bool
) -> Capabilities:
    """The session's capabilities.

    *body* is the entered embodiment, or ``None`` when not even the computer could be entered;
    *kind* is which body it is; *voiced* whether it has a voice by its config (the robot always, the
    computer only with a `tts` section); *speech_ready* whether the speech-recognition engine was
    built. ``acts`` and ``perceives`` are read from what the entered body returns, never assumed
    from its kind: a robot with no face detector perceives nothing.

    ``speaks_aloud`` follows the config, not the voice's health: both embodiments keep a voice
    wired when its engine failed to build, answering each line with the error.
    """
    if body is None:
        return Capabilities(body="none", hears_speech=speech_ready)
    return Capabilities(
        body=kind,
        speaks_aloud=voiced,
        hears_speech=speech_ready,
        acts=bool(body.commands()),
        perceives=bool(body.inputs()),
    )
