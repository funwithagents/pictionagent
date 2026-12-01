"""The three rounds on the computer, spoken (specs/e2e.md, "The rounds")."""

from __future__ import annotations

import scenarios
from scenarios import E2E


def test_guessed(computer_spoken: E2E) -> None:
    scenarios.guessed(computer_spoken)


def test_revealed(computer_spoken: E2E) -> None:
    scenarios.revealed(computer_spoken)


def test_cancelled(computer_spoken: E2E) -> None:
    scenarios.cancelled(computer_spoken)
