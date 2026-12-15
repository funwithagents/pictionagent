"""`celebrate`: a happy emotion on a right guess, a capability bound to the robot
(specs/celebrate.md).

It plays through the robot's bridge, the body's public surface, typed by the one method it needs
(``EmotionPlayer``), so the package imports nothing of the robot's libraries and loads on a base
install. Its section, ``celebrate.md``, teaches the robot's emotions in the game; it names
`play_emotion`, so the capability requires `robot_control`.
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from importlib.resources import files
from typing import Protocol

from wica_interaction.capability import Capability

CELEBRATE = "celebrate"


class EmotionPlayer(Protocol):
    """What `celebrate` plays through: the robot's bridge, or a test's fake."""

    async def play_emotion(self, name: str) -> object:
        """Play the emotion *name*, returning once it has played; raise when it cannot."""
        ...


def celebrate_instructions() -> str:
    """`celebrate`'s section, as packaged."""
    return (
        (files(__package__ or "") / "celebrate.md").read_text(encoding="utf-8").strip()
    )


class CelebrateCapability(Capability):
    """`celebrate`, over *player* with the *emotions* it picks from (specs/celebrate.md)."""

    embodiment = "reachy"

    def __init__(
        self,
        player: EmotionPlayer,
        emotions: Sequence[str],
        *,
        name: str = CELEBRATE,
    ) -> None:
        if not emotions:
            message = "celebrate needs at least one emotion"
            raise ValueError(message)
        self.player = player
        self.emotions: tuple[str, ...] = tuple(emotions)
        self._last: str | None = None
        super().__init__(
            name,
            "Celebrate a right guess with a short, happy emotion of the robot",
            commands=[self.celebrate],
            instructions=celebrate_instructions(),
            requires=("robot_control",),
        )

    async def celebrate(self) -> str:
        """Celebrate a right guess: plays a short, happy emotion on your body, chosen for you.
        It takes no argument and completes once the emotion has played."""
        # Never the same emotion twice in a row when there is a choice: the last one goes last.
        order = random.sample(self.emotions, len(self.emotions))
        if self._last in order and len(order) > 1:
            order.remove(self._last)
            order.append(self._last)
        why = ""
        for emotion in order:
            try:
                await self.player.play_emotion(emotion)
            except Exception as exc:  # noqa: BLE001 - a refusal is the host's to read, never a raise
                why = str(exc) or type(exc).__name__
                continue
            self._last = emotion
            return "OK — celebrated."
        return f"celebrate failed: {why}."
