"""The game's section of the host's prompt (specs/persona.md).

WICA Interaction composes the host's prompt: the persona (the host's character, from the file the
config names), then one section per capability, then WICA's primer. The game is one capability,
and its section is assembled here from fragments packaged with it (``instructions/*.md``), chosen by
the ``Setup``: what else the session holds. So the game's rules are never told of a voice, ears or
a body the session does not have.

In ``players_in_view.md``, a paragraph between ``<!-- if follows -->`` and ``<!-- end -->`` is kept
only when the setup has that capability. Nothing here names a body type: what is said of one body
(what it is, how it celebrates a right guess) is that body's part of the persona, which the config
names (specs/persona.md, "The body's part").
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from importlib.resources import files

GRACE_PLACEHOLDER = "{grace_seconds}"

_CONDITIONAL = re.compile(
    r"<!-- if (?P<capability>\w+) -->\n(?P<body>.*?)<!-- end -->\n?", re.DOTALL
)


@dataclass(frozen=True)
class Setup:
    """What the game's rules must know of the rest of the session (specs/capability.md, "The
    setup"), read from the capabilities it holds, never from the config."""

    spoken: bool = False  # the host's voice is a spoken one (a body's `speech`)
    hears_speech: bool = False  # `hearing` is there: the players may speak
    perceives: bool = False  # the body sees the players (a `people`)
    follows: bool = False  # the body can follow one with its head (a `tracking`)


def fragment(name: str) -> str:
    """The packaged fragment *name* (``"game_rules"``, ``"players_in_view"``...), as written."""
    return (files(__package__ or "") / "instructions" / f"{name}.md").read_text(
        encoding="utf-8"
    )


def _keep_if(text: str, setup: Setup) -> str:
    """*text* with each conditional paragraph kept, without its markers, or dropped."""

    def resolve(match: re.Match[str]) -> str:
        keep = getattr(setup, match.group("capability"))
        return match.group("body") if keep else ""

    return _CONDITIONAL.sub(resolve, text)


def game_instructions(setup: Setup, *, grace_seconds: int) -> str:
    """The game's section for a session with *setup*: the game rules, then what the setup calls
    for. Pure: the setup in, the text out."""
    parts = [fragment("game_rules").replace(GRACE_PLACEHOLDER, str(grace_seconds))]
    if setup.spoken:
        parts.append(fragment("speaking_aloud"))
    if setup.hears_speech:
        parts.append(fragment("hearing_speech"))
    parts.append(fragment("hearing_typed"))
    if setup.perceives:
        parts.append(_keep_if(fragment("players_in_view"), setup))
    return "\n\n".join(re.sub(r"\n{3,}", "\n\n", part).strip() for part in parts)
