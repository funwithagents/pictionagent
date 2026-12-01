"""The host's system prompt, assembled for each session (specs/persona.md).

The parts, in order: the host's character (the file the config names, the one part meant to be
edited), the game rules, how the host speaks, how it hears the players, its body's rules, and the
body's own addendum (the robot's emotion names, the players in view). The fragments ship in the
package (``persona/*.md``) because they must match the code; each is chosen by the session's
capabilities, so the host is never told of a voice, ears or a body it does not have.

In a body fragment, a paragraph between ``<!-- if acts -->`` (or ``perceives``) and
``<!-- end -->`` is kept only when the body has that capability.
"""

from __future__ import annotations

import re
from importlib.resources import files

from pictionagent.capabilities import Capabilities

GRACE_PLACEHOLDER = "{grace_seconds}"

_CONDITIONAL = re.compile(
    r"<!-- if (?P<capability>\w+) -->\n(?P<body>.*?)<!-- end -->\n?", re.DOTALL
)


def fragment(name: str) -> str:
    """The packaged fragment *name* (``"game_rules"``, ``"reachy"``...), as written."""
    return (files("pictionagent") / "persona" / f"{name}.md").read_text(
        encoding="utf-8"
    )


def _keep_if(text: str, capabilities: Capabilities) -> str:
    """*text* with each conditional paragraph kept, without its markers, or dropped."""

    def resolve(match: re.Match[str]) -> str:
        keep = getattr(capabilities, match.group("capability"))
        return match.group("body") if keep else ""

    return _CONDITIONAL.sub(resolve, text)


def assemble_persona(
    character: str,
    capabilities: Capabilities,
    *,
    grace_seconds: int,
    body_addendum: str = "",
) -> str:
    """The whole system prompt for a session with *capabilities*.

    *character* is the host's character, as read from its file; *body_addendum* is the entered
    body's ``prompt_addendum`` (empty without a body). Pure: text in, text out."""
    parts = [
        character.strip(),
        fragment("game_rules").replace(GRACE_PLACEHOLDER, str(grace_seconds)),
        fragment("speaking_aloud" if capabilities.speaks_aloud else "speaking_text"),
        fragment("hearing_speech" if capabilities.hears_speech else "hearing_typed"),
    ]
    if capabilities.body == "reachy":
        parts.append(_keep_if(fragment("reachy"), capabilities))
    sections = "\n\n".join(re.sub(r"\n{3,}", "\n\n", part).strip() for part in parts)
    if body_addendum.strip():
        # The embodiments write their addendum to follow a prompt directly (it opens with a blank
        # line and its own heading), so it is appended as written.
        sections += "\n\n" + body_addendum.strip()
    return sections + "\n"
