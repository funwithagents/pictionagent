"""The three rounds on the reachy setup (specs/e2e.md, "The rounds")."""

from __future__ import annotations

import pytest
import scenarios
from scenarios import E2E

# The player is a portrait in the simulator's scene, seen through the robot's camera: the bridge's
# plugin skips these rounds, saying which, when the simulator has no camera image or no portraits
# (a headless simulator on macOS renders no camera). Registered by the plugin, which is loaded only
# with PICTIONAGENT_E2E_REACHY=1, hence the guard.
pytestmark = [pytest.mark.requires("camera", "props:face")]


def test_guessed(reachy: E2E) -> None:
    # The robot celebrates every right guess, before it ends the round.
    scenarios.guessed(reachy, celebrates_with="play_emotion")


def test_revealed(reachy: E2E) -> None:
    scenarios.revealed(reachy)


def test_cancelled(reachy: E2E) -> None:
    scenarios.cancelled(reachy)
