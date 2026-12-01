"""The three rounds on the computer setup (specs/e2e.md, "The rounds")."""

from __future__ import annotations

import scenarios
from scenarios import E2E


def test_guessed(computer: E2E) -> None:
    scenarios.guessed(computer)


def test_revealed(computer: E2E) -> None:
    scenarios.revealed(computer)


def test_cancelled(computer: E2E) -> None:
    scenarios.cancelled(computer)
