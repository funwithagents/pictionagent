"""The config file's loader (specs/configuration.md)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from wica_interaction.computer.config import ComputerConfig
from wica_interaction.reachy.config import ReachyConfig

from pictionagent.config import DEFAULT_CATEGORIES, GameConfig, load_config

WICA = {
    "agent": {
        "provider": "anthropic",
        "model": "claude-haiku-5-5",
        "api_key_env": "PICTIONAGENT_TEST_UNSET_KEY",
        "system_prompt_file": "prompts/host.md",
    }
}
ASR = {
    "engine": {
        "module": {
            "type": "deepgram-v2",
            "api_key_env": "PICTIONAGENT_TEST_UNSET_DEEPGRAM",
            "model": "flux-general-en",
        },
        "audio_source": {"type": "input-device"},
    }
}
TTS = {"engine": {"module": {"type": "phonon", "voice": "Micah"}}}
AUDIO_PROCESSING = {"echo_cancellation": {"enabled": True, "stream_delay_ms": 50}}


def write(tmp_path: Path, document: Any, name: str = "config.json") -> str:
    path = tmp_path / name
    path.write_text(json.dumps(document), encoding="utf-8")
    return str(path)


def smallest(**sections: Any) -> dict[str, Any]:
    return {"wica": WICA, "game": {}, **sections}


# --- The whole file -------------------------------------------------------------------------------


def test_the_smallest_file_is_the_computer_without_a_voice(tmp_path: Path) -> None:
    config = load_config(write(tmp_path, smallest()))

    assert config.game == GameConfig()
    assert config.game.categories == DEFAULT_CATEGORIES
    assert config.asr is None
    assert isinstance(config.body, ComputerConfig)
    assert config.body.tts_engine is None
    assert not config.body.processing_on
    assert config.wica.agent.model == "claude-haiku-5-5"


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (None, "could not read"),
        ("{not json", "invalid JSON"),
        ("[1, 2]", "must contain a JSON object"),
    ],
)
def test_an_unreadable_file_is_refused_naming_it(
    tmp_path: Path, content: str | None, expected: str
) -> None:
    path = tmp_path / "config.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")

    with pytest.raises(ValueError, match=expected) as raised:
        load_config(str(path))
    # The loader names the file as Python writes it (`'C:\\...'` on Windows), so compare that.
    assert repr(str(path)) in str(raised.value)


def test_an_unknown_section_is_refused_naming_it(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="unknown section.*'vision'"):
        load_config(write(tmp_path, smallest(vision={"enabled": True})))


@pytest.mark.parametrize("section", ["wica", "game"])
@pytest.mark.parametrize("how", ["absent", "null"])
def test_a_required_section_missing_is_refused(
    tmp_path: Path, section: str, how: str
) -> None:
    document = smallest()
    if how == "absent":
        del document[section]
    else:
        document[section] = None

    with pytest.raises(ValueError, match=f"missing required section.*'{section}'"):
        load_config(write(tmp_path, document))


@pytest.mark.parametrize(
    ("sections", "expected"),
    [
        ({"reachy": {}, "tts": TTS}, "'reachy' and 'tts'"),
        (
            {"reachy": {}, "audio_processing": AUDIO_PROCESSING},
            "'reachy' and 'audio_processing'",
        ),
        (
            {"tts": TTS, "audio_processing": AUDIO_PROCESSING},
            "'audio_processing' needs",
        ),
        (
            {"audio_processing": AUDIO_PROCESSING},
            "'audio_processing' needs",
        ),
    ],
)
def test_a_rule_across_sections_is_refused(
    tmp_path: Path, sections: dict[str, Any], expected: str
) -> None:
    with pytest.raises(ValueError, match=expected):
        load_config(write(tmp_path, smallest(**sections)))


def test_a_section_set_to_null_is_off(tmp_path: Path) -> None:
    config = load_config(
        write(
            tmp_path, smallest(asr=None, tts=None, reachy=None, audio_processing=None)
        )
    )

    assert config.asr is None
    assert isinstance(config.body, ComputerConfig)
    assert config.body.tts_engine is None


def test_a_file_loads_with_every_key_variable_unset(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("PICTIONAGENT_TEST_UNSET_KEY", "PICTIONAGENT_TEST_UNSET_DEEPGRAM"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv("PICTIONAGENT_HF_TOKEN", raising=False)

    config = load_config(write(tmp_path, smallest(asr=ASR, tts=TTS)))

    assert config.asr is not None


def test_the_character_file_resolves_against_the_config_directory(
    tmp_path: Path,
) -> None:
    folder = tmp_path / "configs"
    folder.mkdir()

    config = load_config(write(folder, smallest()))

    prompt = config.wica.agent.system_prompt_file
    assert prompt is not None
    assert Path(prompt) == folder / "prompts" / "host.md"


# --- The body -------------------------------------------------------------------------------------


def test_speech_recognition_alone_is_the_computer_without_a_voice(
    tmp_path: Path,
) -> None:
    config = load_config(write(tmp_path, smallest(asr=ASR)))

    assert config.asr is not None
    assert config.asr.module.type == "deepgram-v2"
    assert isinstance(config.body, ComputerConfig)
    assert config.body.tts_engine is None
    assert config.body.app.asr_engine is config.asr


def test_noise_suppression_needs_no_voice(tmp_path: Path) -> None:
    document = smallest(
        asr=ASR, audio_processing={"noise_suppression": {"enabled": True, "level": 2}}
    )

    body = load_config(write(tmp_path, document)).body

    assert isinstance(body, ComputerConfig)
    assert body.tts_engine is None
    assert body.processing_on
    assert not body.echo_cancellation_on


def test_a_voice_gives_the_computer_body(tmp_path: Path) -> None:
    config = load_config(write(tmp_path, smallest(asr=ASR, tts=TTS)))

    body = config.body
    assert isinstance(body, ComputerConfig)
    assert body.tts_engine is not None
    assert body.tts_engine.module["type"] == "phonon"
    assert body.app.wica is config.wica
    assert body.app.asr_engine is config.asr
    assert not body.audio_processing.any_enabled


def test_the_computer_body_carries_the_audio_processing(tmp_path: Path) -> None:
    config = load_config(
        write(tmp_path, smallest(asr=ASR, tts=TTS, audio_processing=AUDIO_PROCESSING))
    )

    body = config.body
    assert isinstance(body, ComputerConfig)
    assert body.audio_processing.echo_cancellation.enabled
    assert body.audio_processing.echo_cancellation.stream_delay_ms == 50
    assert not body.audio_processing.noise_suppression.enabled


def test_a_misspelt_audio_processing_field_is_refused(tmp_path: Path) -> None:
    document = smallest(
        asr=ASR, tts=TTS, audio_processing={"echo_cancelation": {"enabled": True}}
    )

    with pytest.raises(ValueError, match="echo_cancelation"):
        load_config(write(tmp_path, document))


def test_a_voice_without_speech_recognition_is_the_spoken_computer(
    tmp_path: Path,
) -> None:
    config = load_config(write(tmp_path, smallest(tts=TTS)))

    assert config.asr is None
    assert isinstance(config.body, ComputerConfig)


def test_a_reachy_section_gives_the_robot_body(tmp_path: Path) -> None:
    config = load_config(write(tmp_path, smallest(asr=ASR, reachy={})))

    body = config.body
    assert isinstance(body, ReachyConfig)
    assert body.app.asr_engine is config.asr


def test_a_reachy_section_that_is_not_an_object_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="'reachy' must be an object"):
        load_config(write(tmp_path, smallest(reachy=[1])))


# --- The `game` section ---------------------------------------------------------------------------


def test_game_fields_take_their_values(tmp_path: Path) -> None:
    game = {
        "categories": [" Fruits ", "Tools"],
        "grace_seconds": 3,
        "segment_delay_ms": 500,
        "n_points": 40,
        "hf_token_env": "MY_TOKEN",
        "celebration_emotions": [" success1 ", "dance1"],
    }

    config = load_config(write(tmp_path, {"wica": WICA, "game": game}))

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
        load_config(write(tmp_path, {"wica": WICA, "game": {field: value}}))


def test_an_unknown_game_field_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="unknown field.*'grace'"):
        load_config(write(tmp_path, {"wica": WICA, "game": {"grace": 3}}))


def test_a_game_section_that_is_not_an_object_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="'game' must be an object"):
        load_config(write(tmp_path, {"wica": WICA, "game": []}))
