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
    body: Embodiment | None, *, kind: Body, speech_ready: bool
) -> Capabilities:
    """The session's capabilities.

    *body* is the entered embodiment, or ``None`` when there is none or entering it failed; *kind*
    is the body the config asked for; *speech_ready* says whether the speech-recognition engine was
    built. A body that failed to enter counts as none, whatever was asked. ``acts`` and
    ``perceives`` are read from what the entered body returns, never assumed from its kind: a robot
    with no face detector perceives nothing.

    ``speaks_aloud`` is true whenever a body is entered: both embodiments keep their voice wired
    when its engine failed to build, answering each line with the error (specs/capabilities.md).
    """
    if body is None:
        return Capabilities(body="none", hears_speech=speech_ready)
    return Capabilities(
        body=kind,
        speaks_aloud=True,
        hears_speech=speech_ready,
        acts=bool(body.commands()),
        perceives=bool(body.inputs()),
    )
