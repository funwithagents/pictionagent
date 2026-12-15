"""The config file's loaders (specs/configuration.md)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from wica_interaction import WicaInteractionConfig

from pictionagent.config import DEFAULT_CATEGORIES, GameConfig, PictionagentConfig

REPO = Path(__file__).resolve().parent.parent

WICA = {
    "agent": {
        "provider": "anthropic",
        "model": "claude-haiku-5-5",
        "api_key_env": "PICTIONAGENT_TEST_UNSET_KEY",
    }
}
HEARING = {
    "type": "hearing",
    "config": {
        "module": {
            "type": "deepgram-v2",
            "api_key_env": "PICTIONAGENT_TEST_UNSET_DEEPGRAM",
            "model": "flux-general-en",
        }
    },
}
COMPUTER = {"computer": {"type": "computer"}}
ROBOT = {
    "reachy": {
        "type": "reachy",
        "config": {
            "backend": "sim",
            "tts": {"module": {"type": "phonon", "voice": "Micah"}},
            "face_detection": {"detector": "yunet", "enabled": True},
        },
    }
}


def _kind(interaction: WicaInteractionConfig) -> str | None:
    """The type of the body *interaction* describes: `computer`, `reachy`."""
    return interaction.body_type.type_name if interaction.body_type else None


def interaction(
    *,
    embodiments: dict[str, Any] | None = None,
    body: tuple[str, list[str]] = ("computer", []),
    hearing: bool = False,
    **extra: Any,
) -> dict[str, Any]:
    """A WICA Interaction section: the body, what of its catalogue is on, and `hearing`."""
    section: dict[str, Any] = {
        "persona_file": "prompts/host.md",
        "wica": WICA,
        "embodiments": embodiments if embodiments is not None else COMPUTER,
        "activated": {
            "embodiment": {
                "name": body[0],
                "devices": ["microphone"] if hearing else [],
                "capabilities": body[1],
            },
            "capabilities": ["hearing"] if hearing else [],
        },
        **extra,
    }
    if hearing:
        section["capabilities"] = {"hearing": HEARING}
    return section


def file(*, game: Any = None, **sections: Any) -> dict[str, Any]:
    document: dict[str, Any] = {
        "game": {} if game is None else game,
        "wica_interaction": interaction(),
    }
    document.update(sections)
    return document


def write(tmp_path: Path, document: Any, name: str = "config.json") -> str:
    path = tmp_path / name
    path.write_text(json.dumps(document), encoding="utf-8")
    return str(path)


def load(tmp_path: Path, document: Any) -> PictionagentConfig:
    return PictionagentConfig.from_json_file(write(tmp_path, document))


# --- The whole file -------------------------------------------------------------------------------


def test_the_smallest_file_is_the_computer_without_a_voice(tmp_path: Path) -> None:
    config = load(tmp_path, file())

    assert config.game == GameConfig()
    assert config.game.categories == DEFAULT_CATEGORIES
    inner = config.wica_interaction
    assert _kind(inner) == "computer"
    assert inner.body.capabilities == ()
    assert inner.capabilities == ()
    assert inner.wica.agent.model == "claude-haiku-5-5"
    assert config.fallback is None


def test_the_three_loaders_build_the_same_config(tmp_path: Path) -> None:
    document = file(wica_interaction=interaction(hearing=True))
    from_file = PictionagentConfig.from_json_file(write(tmp_path, document))
    from_text = PictionagentConfig.from_json(
        json.dumps(document), base_dir=str(tmp_path)
    )
    from_data = PictionagentConfig.from_dict(document, base_dir=str(tmp_path))

    for loaded in (from_text, from_data):
        assert loaded.game == from_file.game
        assert (
            loaded.wica_interaction.persona_file
            == from_file.wica_interaction.persona_file
        )
        assert loaded.wica_interaction.body == from_file.wica_interaction.body
        assert [d.name for d in loaded.wica_interaction.capabilities] == ["hearing"]


def test_the_persona_file_resolves_against_the_files_directory(tmp_path: Path) -> None:
    folder = tmp_path / "configs"
    folder.mkdir()
    config = PictionagentConfig.from_json_file(write(folder, file()))

    assert config.wica_interaction.persona_file == str(folder / "prompts" / "host.md")


@pytest.mark.parametrize("missing", ["game", "wica_interaction"])
def test_a_missing_section_is_refused(tmp_path: Path, missing: str) -> None:
    document = file()
    del document[missing]
    with pytest.raises(ValueError, match=f"missing required section.*{missing!r}"):
        load(tmp_path, document)


def test_an_unknown_section_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="unknown section.*'wica'"):
        load(tmp_path, file(wica=WICA))


def test_a_key_written_twice_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "twice.json"
    path.write_text(
        '{"game": {}, "game": {}, "wica_interaction": {}}', encoding="utf-8"
    )
    with pytest.raises(ValueError, match="twice"):
        PictionagentConfig.from_json_file(str(path))
    with pytest.raises(ValueError, match="twice"):
        PictionagentConfig.from_json('{"game": {}, "game": {}}')


def test_a_problem_in_the_wica_interaction_section_names_it(tmp_path: Path) -> None:
    """WICA Interaction checks its own section, its message naming this file and the section."""
    section = interaction(
        body=("computer", ["speech"])
    )  # `speech` with no voice configured
    path = write(tmp_path, file(wica_interaction=section))
    with pytest.raises(ValueError, match=r"wica_interaction'.*speech"):
        PictionagentConfig.from_json_file(path)


def test_a_wica_interaction_section_that_is_not_an_object_is_refused(
    tmp_path: Path,
) -> None:
    with pytest.raises(ValueError, match="'wica_interaction' must be an object"):
        load(tmp_path, file(wica_interaction=[]))


# --- The robot's fallback -------------------------------------------------------------------------


def test_a_robot_falls_back_on_the_computer_with_hearing_kept(tmp_path: Path) -> None:
    section = interaction(
        embodiments=ROBOT,
        body=("reachy", ["speech", "robot_control", "people", "tracking"]),
        hearing=True,
    )
    config = load(tmp_path, file(wica_interaction=section))

    assert _kind(config.wica_interaction) == "reachy"
    fallback = config.fallback
    assert fallback is not None
    assert _kind(fallback) == "computer"
    assert fallback.body.capabilities == ()
    assert [d.name for d in fallback.capabilities] == ["hearing"]
    # `hearing` parsed again against the computer's microphone, the default input device.
    (hearing,) = fallback.capabilities
    assert hearing.settings.audio_source.type == "input-device"
    assert fallback.persona_file == config.wica_interaction.persona_file


# --- The game section -----------------------------------------------------------------------------


def test_game_fields_take_their_values(tmp_path: Path) -> None:
    game = {
        "categories": [" Fruits ", "Tools"],
        "grace_seconds": 3,
        "segment_delay_ms": 500,
        "n_points": 40,
        "hf_token_env": "MY_TOKEN",
        "celebration_emotions": [" success1 ", "dance1"],
    }

    config = load(tmp_path, file(game=game))

    assert config.game == GameConfig(
        categories=("Fruits", "Tools"),
        grace_seconds=3,
        segment_delay_ms=500.0,
        n_points=40,
        hf_token_env="MY_TOKEN",
        celebration_emotions=("success1", "dance1"),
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
        ("celebration_emotions", []),
        ("celebration_emotions", "success1"),
        ("celebration_emotions", ["success1", ""]),
        ("hf_token_env", ""),
        ("hf_token_env", None),
    ],
)
def test_a_wrong_game_field_is_refused_naming_it(
    tmp_path: Path, field: str, value: Any
) -> None:
    with pytest.raises(ValueError, match=f"game.{field} must be"):
        load(tmp_path, file(game={field: value}))


def test_an_unknown_game_field_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="unknown field.*'grace'"):
        load(tmp_path, file(game={"grace": 3}))


def test_a_game_section_that_is_not_an_object_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="'game' must be an object"):
        load(tmp_path, file(game=[]))


# --- The committed configs ------------------------------------------------------------------------


@pytest.mark.parametrize(
    "path",
    [
        "config.computer.example.json",
        "config.computer-voice.example.json",
        "config.reachy.example.json",
        "tests-e2e/configs/computer-typed.json",
        "tests-e2e/configs/computer-spoken.json",
        "tests-e2e/configs/reachy.json",
    ],
)
def test_each_committed_config_loads(path: str) -> None:
    config = PictionagentConfig.from_json_file(str(REPO / path))

    assert config.wica_interaction.persona_file is not None
    assert Path(config.wica_interaction.persona_file).exists()
    assert (config.fallback is not None) == (_kind(config.wica_interaction) == "reachy")
