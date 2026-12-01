"""The three rounds on the computer, typed (specs/e2e.md, "The rounds")."""

from __future__ import annotations

import scenarios
from scenarios import E2E


def test_guessed(computer_typed: E2E) -> None:
    scenarios.guessed(computer_typed)


def test_revealed(computer_typed: E2E) -> None:
    scenarios.revealed(computer_typed)


def test_cancelled(computer_typed: E2E) -> None:
    scenarios.cancelled(computer_typed)
