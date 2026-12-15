"""The `game` section: the game's own settings (specs/configuration.md).

Every field has a default; ``GameConfig.from_dict`` reads the section and raises ``ValueError``
naming the file and the field on the first problem.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class _Field:
    """One field of the `game` section: declared once, read by ``GameConfig.from_dict``."""

    name: str
    default: Any
    check: Callable[[Any], bool]
    requirement: str  # what a valid value is, in the error's words


def _is_int(value: Any) -> bool:
    # bool is a subclass of int: a `true` must not load as 1.
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _valid_categories(value: Any) -> bool:
    if not isinstance(value, list) or not value:
        return False
    if not all(isinstance(c, str) and c.strip() for c in value):
        return False
    return len({c.strip().casefold() for c in value}) == len(value)


def _valid_emotions(value: Any) -> bool:
    return (
        isinstance(value, list)
        and bool(value)
        and all(isinstance(name, str) and name.strip() for name in value)
    )


DEFAULT_CATEGORIES = ("Animals", "Monuments", "Vehicles")
# Happy emotions of the Reachy Mini library that last under 3.5 s: a celebration should not keep
# the players waiting for the host's words (specs/commands.md, "The celebration").
DEFAULT_CELEBRATION_EMOTIONS = (
    "success1",
    "success2",
    "enthusiastic1",
    "enthusiastic2",
    "proud3",
)

GAME_FIELDS: tuple[_Field, ...] = (
    _Field(
        "categories",
        list(DEFAULT_CATEGORIES),
        _valid_categories,
        "a non-empty list of non-empty strings, without duplicates ignoring case",
    ),
    _Field(
        "grace_seconds",
        20,
        lambda v: _is_int(v) and 1 <= v <= 120,
        "an integer from 1 to 120",
    ),
    _Field(
        "segment_delay_ms",
        250,
        lambda v: _is_number(v) and v >= 0,
        "a number, 0 or more",
    ),
    _Field(
        "n_points",
        60,
        lambda v: _is_int(v) and 3 <= v <= 500,
        "an integer from 3 to 500",
    ),
    _Field(
        "hf_token_env",
        "PICTIONAGENT_HF_TOKEN",
        lambda v: isinstance(v, str) and bool(v.strip()),
        "the name of an environment variable",
    ),
    _Field(
        "celebration_emotions",
        list(DEFAULT_CELEBRATION_EMOTIONS),
        _valid_emotions,
        "a non-empty list of emotion names",
    ),
)


@dataclass(frozen=True)
class GameConfig:
    """The `game` section: the game's own settings, every one with a default (specs/configuration.md)."""

    categories: tuple[str, ...] = DEFAULT_CATEGORIES
    grace_seconds: int = 20
    segment_delay_ms: float = 250.0
    n_points: int = 60
    hf_token_env: str = "PICTIONAGENT_HF_TOKEN"
    celebration_emotions: tuple[str, ...] = DEFAULT_CELEBRATION_EMOTIONS

    @classmethod
    def from_dict(cls, data: Any, *, path: str) -> GameConfig:
        """Read the section; ``ValueError`` naming the file and the field on the first problem."""
        if not isinstance(data, dict):
            message = f"config file {path!r}: section 'game' must be an object"
            raise ValueError(message)  # noqa: TRY004 - one error type for a bad file
        known = {f.name for f in GAME_FIELDS}
        unknown = sorted(set(data) - known)
        if unknown:
            raise ValueError(
                f"config file {path!r}: section 'game' has unknown field(s): "
                f"{', '.join(repr(k) for k in unknown)}"
            )
        values: dict[str, Any] = {}
        for spec in GAME_FIELDS:
            value = data.get(spec.name, spec.default)
            if not spec.check(value):
                raise ValueError(
                    f"config file {path!r}: game.{spec.name} must be {spec.requirement}, "
                    f"got {value!r}"
                )
            values[spec.name] = value
        return cls(
            categories=tuple(c.strip() for c in values["categories"]),
            grace_seconds=values["grace_seconds"],
            segment_delay_ms=float(values["segment_delay_ms"]),
            n_points=values["n_points"],
            hf_token_env=values["hf_token_env"].strip(),
            celebration_emotions=tuple(
                name.strip() for name in values["celebration_emotions"]
            ),
        )
