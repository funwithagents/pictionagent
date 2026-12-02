"""The one config file a session is built from (specs/configuration.md).

A JSON object with one key per section. Each section holds exactly the document its owner's loader
expects and is handed to that loader's ``from_dict``, so field-level validation and defaults are
the owner's; this module owns only what spans sections — which sections may appear, the rules
across them, which body they describe — and the ``game`` section, which is Pictionagent's own.

Nothing is resolved here: no environment variable and no prompt file is read, so a file loads with
its keys unset. Everything that can be wrong with a file raises ``ValueError``, with the owner's
message unchanged for a field-level problem, so the entry point has one thing to catch.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from asr_engine.config import ASREngineConfig
from reachy_mini_bridge.config import ReachyMiniConfig
from tts_engine.config import TTSEngineConfig
from wica.config import WicaConfig
from wica_interaction.computer.config import (
    CameraConfig,
    ComputerConfig,
    _audio_processing_config,  # pyright: ignore[reportPrivateUsage]
)
from wica_interaction.config import AppConfig, engine_block, read_config_file
from wica_interaction.reachy.config import ReachyConfig

# Every top-level key a file may carry; the first two are required. Absent and `null` mean off.
SECTIONS = frozenset({"wica", "game", "asr", "tts", "audio_processing", "reachy"})
REQUIRED_SECTIONS = ("wica", "game")


# --- The `game` section ---------------------------------------------------------------------------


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


# --- The whole file -------------------------------------------------------------------------------


@dataclass(frozen=True)
class PictionagentConfig:
    """What a session is built from. ``asr`` is ``None`` without speech recognition. ``body`` is
    WICA Interaction's config object for the embodiment to build: the loader always sets it (the
    robot, or the computer with or without a voice); ``None``, for a config built in code, means
    the computer without a voice."""

    wica: WicaConfig
    game: GameConfig = field(default_factory=GameConfig)
    asr: ASREngineConfig | None = None
    body: ComputerConfig | ReachyConfig | None = None


def config_problems(data: Mapping[str, Any]) -> list[str]:
    """What is wrong across the sections of *data*, in plain words; empty when nothing is.

    An absent and a ``null`` section are alike (off)."""
    on = {key for key in SECTIONS if data.get(key) is not None}
    problems: list[str] = []
    if "reachy" in on and "tts" in on:
        problems.append(
            "'reachy' and 'tts' cannot both be set: the robot speaks with its own voice, "
            "configured in its section"
        )
    if "reachy" in on and "audio_processing" in on:
        problems.append(
            "'reachy' and 'audio_processing' cannot both be set: the robot cancels its own echo"
        )
    if "audio_processing" in on and "asr" not in on:
        problems.append(
            "'audio_processing' needs 'asr': it cleans the microphone the recogniser reads"
        )
    return problems


def load_config(path: str) -> PictionagentConfig:
    """Load the config file at *path* (specs/configuration.md, "The loader").

    In order: read and parse the file, refuse an unknown section, a missing required one and a
    broken rule across sections, then hand each section to its owner's loader. Relative paths
    resolve against the file's directory. Raises ``ValueError`` for anything wrong with the file.
    """
    data = read_config_file(path)
    unknown = sorted(set(data) - SECTIONS)
    if unknown:
        raise ValueError(
            f"config file {path!r}: unknown section(s): "
            f"{', '.join(repr(k) for k in unknown)}"
        )
    missing = [key for key in REQUIRED_SECTIONS if data.get(key) is None]
    if missing:
        raise ValueError(
            f"config file {path!r} is missing required section(s): "
            f"{', '.join(repr(k) for k in missing)}"
        )
    problems = config_problems(data)
    if problems:
        raise ValueError(f"config file {path!r}: {problems[0]}")

    base_dir = os.path.dirname(path)
    wica = WicaConfig.from_dict(data["wica"], base_dir=base_dir)
    game = GameConfig.from_dict(data["game"], path=path)
    asr = (
        ASREngineConfig.from_dict(
            engine_block(data["asr"], name="asr", path=path), base_dir=base_dir
        )
        if data.get("asr") is not None
        else None
    )
    return PictionagentConfig(
        wica=wica,
        game=game,
        asr=asr,
        body=_body(data, wica=wica, asr=asr, path=path, base_dir=base_dir),
    )


def _app(wica: WicaConfig, asr: ASREngineConfig | None) -> AppConfig:
    """WICA Interaction's shared sections. Its speech-recognition field is required: without an
    `asr` section it gets ``ASREngineConfig()``, every field at its default, which nothing reads —
    of both embodiments only the computer's audio processing does, and the rules across sections
    allow it only together with `asr`."""
    return AppConfig(
        wica=wica, asr_engine=asr if asr is not None else ASREngineConfig()
    )


def voiceless_computer(wica: WicaConfig, asr: ASREngineConfig | None) -> ComputerConfig:
    """The computer with no voice and no processing: the body of a config with neither `reachy`
    nor `tts`, and the one a session falls back to when the robot cannot be entered."""
    return ComputerConfig(
        app=_app(wica, asr),
        tts_engine=None,
        audio_processing=_audio_processing_config(None, path=""),
        camera=CameraConfig(),
    )


def _body(
    data: Mapping[str, Any],
    *,
    wica: WicaConfig,
    asr: ASREngineConfig | None,
    path: str,
    base_dir: str,
) -> ComputerConfig | ReachyConfig:
    """The body the sections describe: `reachy` gives the robot; otherwise the computer, with the
    `tts` section as its voice, or none."""
    app = _app(wica, asr)
    reachy = data.get("reachy")
    if reachy is not None:
        if not isinstance(reachy, dict):
            message = f"config file {path!r}: section 'reachy' must be an object"
            raise ValueError(message)
        return ReachyConfig(
            app=app, reachy=ReachyMiniConfig.from_dict(reachy, base_dir=base_dir)
        )
    return ComputerConfig(
        app=app,
        tts_engine=(
            TTSEngineConfig.from_dict(
                engine_block(data["tts"], name="tts", path=path), base_dir=base_dir
            )
            if data.get("tts") is not None
            else None
        ),
        audio_processing=_audio_processing_config(
            data.get("audio_processing"), path=path
        ),
        camera=CameraConfig(),
    )
