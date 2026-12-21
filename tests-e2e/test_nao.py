"""The three rounds on the Nao setup, on naoqi-sim (specs/e2e.md, "The rounds")."""

from __future__ import annotations

import scenarios
from scenarios import E2E


def test_guessed(nao: E2E) -> None:
    # The Nao celebrates every right guess with a reaction, before it ends the round.
    scenarios.guessed(nao, celebrates_with="play_reaction")


def test_revealed(nao: E2E) -> None:
    scenarios.revealed(nao)


def test_cancelled(nao: E2E) -> None:
    scenarios.cancelled(nao)
