"""The one config file a session is built from (specs/configuration.md).

A JSON object with two sections: `game`, the game's own settings, and `wica_interaction`, a WICA
Interaction config, whole, for the agent, the body and what is activated. The second is loaded and
checked by WICA Interaction (`WicaInteractionConfig.from_dict`), so every rule of its own is its,
with its messages; the game reads the `game` section (`pictionagent.capabilities.game.config`); this module owns
the file and the robot's fallback on the computer.

Loaded like every config of the family: from a dict, a JSON string or a JSON file. Nothing is
resolved here: no environment variable and no prompt file is read, so a file loads with its keys
unset. Everything that can be wrong with a file raises ``ValueError``, so the entry point has one
thing to catch.
"""

from __future__ import annotations

import copy
import json
import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from wica_interaction.config import WicaInteractionConfig, read_config_file

from pictionagent.capabilities.game.config import GameConfig

# The two top-level keys a file carries, both required.
SECTIONS = ("game", "wica_interaction")
# The body the robot falls back to (specs/configuration.md, "The fallback").
FALLBACK_BODY = "computer"
# The computer's devices, all on in the fallback: what its capabilities may need.
FALLBACK_DEVICES = ("microphone", "speaker", "camera")


# --- The whole file -------------------------------------------------------------------------------


@dataclass(frozen=True)
class PictionagentConfig:
    """What a session is built from: the game's settings, the WICA Interaction config, and, on a
    robot, the same config with the computer as the body, what the session falls back to when the
    robot cannot be entered (specs/configuration.md)."""

    game: GameConfig
    wica_interaction: WicaInteractionConfig
    fallback: WicaInteractionConfig | None = None

    @classmethod
    def from_dict(
        cls,
        data: Mapping[str, Any],
        *,
        base_dir: str | None = None,
        source: str | None = None,
    ) -> PictionagentConfig:
        """From an already-parsed document. Relative paths (the persona file) resolve against
        *base_dir*, the working directory when ``None``; *source* names the document in error
        messages."""
        where = source if source is not None else "<config>"
        unknown = sorted(set(data) - set(SECTIONS))
        if unknown:
            raise ValueError(
                f"config file {where!r}: unknown section(s): "
                f"{', '.join(repr(k) for k in unknown)} (a file holds {SECTIONS[0]!r} and "
                f"{SECTIONS[1]!r})"
            )
        missing = [key for key in SECTIONS if data.get(key) is None]
        if missing:
            raise ValueError(
                f"config file {where!r} is missing required section(s): "
                f"{', '.join(repr(k) for k in missing)}"
            )
        game = GameConfig.from_dict(data["game"], path=where)
        section = data["wica_interaction"]
        if not isinstance(section, Mapping):
            raise ValueError(  # noqa: TRY004 - one error type for a bad file
                f"config file {where!r}: section 'wica_interaction' must be an object "
                "(a WICA Interaction config)"
            )
        inner = f"{where}: wica_interaction"
        interaction = WicaInteractionConfig.from_dict(
            section, base_dir=base_dir, source=inner
        )
        fallback = None
        body_type = interaction.body_type
        if body_type is None or body_type.type_name != FALLBACK_BODY:
            fallback = WicaInteractionConfig.from_dict(
                _on_the_computer(section),
                base_dir=base_dir,
                source=f"{inner} (fallback)",
            )
        return cls(game=game, wica_interaction=interaction, fallback=fallback)

    @classmethod
    def from_json(
        cls, text: str, *, base_dir: str | None = None, source: str | None = None
    ) -> PictionagentConfig:
        """From a JSON string: like ``from_dict``, a key written twice refused."""
        where = source if source is not None else "<config>"
        return cls.from_dict(_parse(text, where), base_dir=base_dir, source=where)

    @classmethod
    def from_json_file(cls, path: str) -> PictionagentConfig:
        """From a JSON file, its relative paths resolving against the file's directory."""
        return cls.from_dict(
            read_config_file(path), base_dir=os.path.dirname(path), source=path
        )


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """A JSON object's pairs as a dict, a key written twice refused: ``json`` keeps the last
    silently, and a duplicated key must never load as the other value."""
    seen: dict[str, Any] = {}
    for key, value in pairs:
        if key in seen:
            raise ValueError(f"key {key!r} is written twice")
        seen[key] = value
    return seen


def _parse(text: str, where: str) -> dict[str, Any]:
    """*text* as a JSON object; ``ValueError`` naming *where* otherwise."""
    try:
        data = json.loads(text, object_pairs_hook=_unique_keys)
    except ValueError as exc:
        raise ValueError(f"invalid JSON in config file {where!r}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"config file {where!r} must contain a JSON object")  # noqa: TRY004
    return data


def _on_the_computer(section: Mapping[str, Any]) -> dict[str, Any]:
    """*section* with the computer as the body, its three devices activated and no capability of
    its catalogue, the definitions kept (specs/configuration.md, "The fallback")."""
    fallback = copy.deepcopy(dict(section))
    fallback["embodiments"] = {FALLBACK_BODY: {"type": FALLBACK_BODY}}
    activated = dict(fallback.get("activated") or {})
    activated["embodiment"] = {
        "name": FALLBACK_BODY,
        "devices": list(FALLBACK_DEVICES),
        "capabilities": [],
    }
    fallback["activated"] = activated
    return fallback
