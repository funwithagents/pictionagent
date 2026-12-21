"""The `game` section, the game's own settings (specs/configuration.md, "The `game` section")."""

from __future__ import annotations

from typing import Any

import pytest

from pictionagent.capabilities.game.config import DEFAULT_CATEGORIES, GameConfig

PATH = "config.json"


def test_game_fields_take_their_values() -> None:
    game = {
        "categories": [" Fruits ", "Tools"],
        "grace_seconds": 3,
        "segment_delay_ms": 500,
        "n_points": 40,
        "hf_token_env": "MY_TOKEN",
    }

    assert GameConfig.from_dict(game, path=PATH) == GameConfig(
        categories=("Fruits", "Tools"),
        grace_seconds=3,
        segment_delay_ms=500.0,
        n_points=40,
        hf_token_env="MY_TOKEN",
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("categories", []),
        ("categories", "Animals"),
        ("categories", ["Animals", ""]),
        ("categories", ["Animals", 3]),
        ("categories", ["Animals", "animals"]),
        ("grace_seconds", 0),
        ("grace_seconds", 121),
        ("grace_seconds", 2.5),
        ("grace_seconds", True),
        ("segment_delay_ms", -1),
        ("segment_delay_ms", "40"),
        ("n_points", 2),
        ("n_points", 501),
        ("hf_token_env", ""),
        ("hf_token_env", None),
    ],
)
def test_a_wrong_game_field_is_refused_naming_it(field: str, value: Any) -> None:
    with pytest.raises(ValueError, match=f"game.{field} must be"):
        GameConfig.from_dict({field: value}, path=PATH)


def test_an_unknown_game_field_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown field.*'grace'"):
        GameConfig.from_dict({"grace": 3}, path=PATH)


def test_the_celebration_emotions_are_refused_pointing_at_the_body_part() -> None:
    # A body celebrates as its part of the persona says (specs/celebrate.md).
    with pytest.raises(
        ValueError, match="celebration_emotions is no longer read.*persona_file"
    ):
        GameConfig.from_dict({"celebration_emotions": ["success1"]}, path=PATH)


def test_a_game_section_that_is_not_an_object_is_refused() -> None:
    with pytest.raises(ValueError, match="'game' must be an object"):
        GameConfig.from_dict([], path=PATH)


def test_an_empty_section_is_every_default() -> None:
    config = GameConfig.from_dict({}, path=PATH)

    assert config == GameConfig()
    assert config.categories == DEFAULT_CATEGORIES
