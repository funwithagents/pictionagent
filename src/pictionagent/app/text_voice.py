"""The text voice: the host's lines read on the page, without a spoken voice (specs/persona.md,
"The text voice").

A small capability of the app, `text_voice`, with WICA Interaction's `TextVoice.say` as its output
and `speaking_text.md`, packaged next to this module, as its section.
"""

from __future__ import annotations

from importlib.resources import files

from wica_interaction.capabilities.page import TextVoice
from wica_interaction.capability import Capability

TEXT_VOICE = "text_voice"


def text_voice_instructions() -> str:
    """The text voice's section: the players read the host's lines on their screen."""
    return (
        (files(__package__ or "") / "speaking_text.md")
        .read_text(encoding="utf-8")
        .strip()
    )


def text_voice() -> Capability:
    """The text voice, to add when no capability gave the host a spoken one."""
    return Capability(
        TEXT_VOICE,
        "Write the host's lines for the players to read on the page",
        output=TextVoice().say,
        instructions=text_voice_instructions(),
    )
