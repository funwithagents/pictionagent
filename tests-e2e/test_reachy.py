"""The three rounds on the reachy setup (specs/e2e.md, "The rounds")."""

from __future__ import annotations

import scenarios
from scenarios import E2E


def test_guessed(reachy: E2E) -> None:
    scenarios.guessed(reachy)


def test_revealed(reachy: E2E) -> None:
    scenarios.revealed(reachy)


def test_cancelled(reachy: E2E) -> None:
    scenarios.cancelled(reachy)
