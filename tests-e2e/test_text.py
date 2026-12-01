"""The three rounds on the text setup (specs/e2e.md, "The rounds")."""

from __future__ import annotations

import scenarios
from scenarios import E2E


def test_guessed(text: E2E) -> None:
    scenarios.guessed(text)


def test_revealed(text: E2E) -> None:
    scenarios.revealed(text)


def test_cancelled(text: E2E) -> None:
    scenarios.cancelled(text)
