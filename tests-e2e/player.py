"""The scripted player (specs/e2e.md, "The player"): says lines, typed or spoken, and knows the
secret. The tier tests the game, not guessing: the player reads the item from the World and says a
right or a wrong guess when the scenario chooses."""

from __future__ import annotations

import asyncio
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from pictionagent.app.controller import GameController
from pictionagent.capabilities.game import world as w

ROOM = Path(__file__).resolve().parent / "room.py"
# The player's voice, not the host's (`Micah`), so a recording tells them apart.
PLAYER_VOICE = "Harper"


class Player(Protocol):
    spoken: bool

    def say(self, text: str) -> None: ...

    def close(self) -> None: ...


def secret(controller: GameController) -> str | None:
    """The item the host is drawing, read from its World."""
    world = controller.world
    value = world.get(w.SECRET_ITEM) if world is not None else None
    return value if isinstance(value, str) else None


class TypedPlayer:
    """Types into the page's box: `submit_utterance`, as the Send button does."""

    spoken = False

    def __init__(self, controller: GameController) -> None:
        self._controller = controller
        self.said: list[str] = []

    def say(self, text: str) -> None:
        self.said.append(text)
        self._controller.submit_utterance(text)

    def close(self) -> None:
        pass


class SpokenPlayer:
    """Speaks into the virtual cable through the room, a process of its own (room.py)."""

    spoken = True

    def __init__(self, device: str, echo_device: str | None = None) -> None:
        self._device = device
        self._echo = echo_device
        self._room: subprocess.Popen[str] | None = None
        self.said: list[str] = []

    def _started(self) -> subprocess.Popen[str]:
        if self._room is None:
            echo = [self._echo] if self._echo is not None else []
            self._room = subprocess.Popen(
                [sys.executable, str(ROOM), self._device, PLAYER_VOICE, *echo],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
            )
            self._expect("ready")
        return self._room

    def _expect(self, word: str) -> None:
        assert self._room is not None and self._room.stdout is not None
        line = self._room.stdout.readline().strip()
        if line != word:
            raise RuntimeError(
                f"the room answered {line!r}, not {word!r} (exit code {self._room.poll()})"
            )

    def say(self, text: str) -> None:
        """Speak *text* into the cable; returns once it has been played."""
        room = self._started()
        assert room.stdin is not None
        self.said.append(text)
        room.stdin.write(" ".join(text.split()) + "\n")
        room.stdin.flush()
        self._expect("done")

    def close(self) -> None:
        if self._room is None:
            return
        if self._room.stdin is not None:
            self._room.stdin.close()
        try:
            self._room.wait(10.0)
        except subprocess.TimeoutExpired:
            self._room.kill()


class SimPlayer:
    """Speaks into a naoqi-sim's microphones: each line synthesized here with the player's voice and
    played through the sim's fake audio source (`sim.fake_audio`), with no cable and no room. The
    sim's microphone also hears the robot's own voice, as a Nao's does."""

    spoken = True
    RATE = 48000  # what the sim's fake source takes

    def __init__(self, fake_audio: Any) -> None:
        self._fake_audio = fake_audio
        self.said: list[str] = []

    def say(self, text: str) -> None:
        """Play *text* into the robot's microphones; returns once it has been played."""
        samples = asyncio.run(self._synthesize(text))
        self.said.append(text)
        self._fake_audio.play(samples, self.RATE)
        time.sleep(len(samples) / self.RATE + 0.1)

    async def _synthesize(self, text: str) -> np.ndarray:
        from tts_engine.config import TTSEngineConfig
        from tts_engine.engine import TTSEngine

        chunks: list[bytes] = []

        class Sink:
            def feed(self, chunk: bytes) -> None:
                chunks.append(chunk)

            def drain(self) -> None:
                pass

        config = TTSEngineConfig.from_dict(
            {"module": {"type": "phonon", "voice": PLAYER_VOICE}}
        )
        async with TTSEngine(config, sink=Sink()) as engine:
            rate = engine.sample_rate
            await engine.say(text)
        voice = np.frombuffer(b"".join(chunks), np.int16).astype(np.float64)
        # To the sim's rate, by linear interpolation: plenty for a recogniser.
        n = round(len(voice) * self.RATE / rate)
        at = np.arange(n) * rate / self.RATE
        return np.interp(at, np.arange(len(voice)), voice).astype(np.int16)

    def close(self) -> None:
        pass
