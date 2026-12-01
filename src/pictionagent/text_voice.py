"""The voice used when no body speaks (specs/session.md, "The text voice").

The output Command is always set, so the model always speaks the same way — inside a `<say>` tag —
and its text outside the tag is always private. With no body, this Command takes the words: it makes
no sound and holds no state; the players read the words on the page, which shows the output
Command's text like any spoken line.
"""

from __future__ import annotations

from wica import OutputStream
from wica_interaction.embodiment import EMPTY_UTTERANCE


async def say(text: OutputStream) -> str:
    """Your words: shown to the players on the screen."""
    words = await text.read()
    # The spoken voices refuse a tag with no letter or digit in it; so does this one, in the same
    # words, so the model learns one rule whatever the setup.
    if not any(c.isalnum() for c in words):
        return EMPTY_UTTERANCE
    return "OK"
