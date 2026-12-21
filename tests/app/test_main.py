"""The `pictionagent` command (specs/app.md)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from pictionagent.app.config import PictionagentConfig
from pictionagent.app.controller import GameController
from pictionagent.app.main import main, open_controller

REPO = Path(__file__).resolve().parents[2]
EXAMPLES = sorted(REPO.glob("config.*.example.json"))


def test_there_are_four_examples() -> None:
    assert [path.name for path in EXAMPLES] == [
        "config.computer-voice.example.json",
        "config.computer.example.json",
        "config.nao.example.json",
        "config.reachy.example.json",
    ]


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.name)
def test_every_example_loads_and_names_a_character_that_exists(path: Path) -> None:
    config = PictionagentConfig.from_json_file(str(path))

    persona = config.wica_interaction.persona_file
    assert persona is not None
    assert Path(persona).is_file()
    # A robot's definition names its part of the persona, and it exists; the computer has none.
    parts = [b.persona_file for b in config.wica_interaction.bodies.values()]
    if config.fallback is not None:  # a robot
        assert parts and all(p is not None and Path(p).is_file() for p in parts)
    else:
        assert all(p is None for p in parts)


class FakeController:
    """What `main` drives, recording the order of its calls."""

    def __init__(self, log: list[str]) -> None:
        self.log = log

    def start(self) -> None:
        self.log.append("start")

    def close(self) -> None:
        self.log.append("close")


class FakePage:
    def __init__(self, log: list[str], *, fail: bool = False) -> None:
        self.log = log
        self.fail = fail
        self.kwargs: dict[str, Any] = {}

    def launch(self, **kwargs: Any) -> None:
        self.kwargs = kwargs
        self.log.append("launch")
        if self.fail:
            raise RuntimeError("port in use")


def test_main_builds_starts_serves_and_closes_in_order() -> None:
    log: list[str] = []
    page = FakePage(log)

    def open_session(path: str) -> Any:
        log.append(f"open {path}")
        return FakeController(log)

    def build(controller: Any) -> FakePage:
        log.append("page")
        return page

    main(
        ["--config", "c.json", "--port", "7861"],
        open_session=open_session,
        page=build,
    )

    assert log == ["open c.json", "page", "start", "launch", "close"]
    assert page.kwargs == {"server_name": "127.0.0.1", "server_port": 7861}


def test_a_failing_launch_still_closes() -> None:
    log: list[str] = []

    with pytest.raises(RuntimeError, match="port in use"):
        main(
            ["--config", "c.json"],
            open_session=lambda path: FakeController(log),  # type: ignore[arg-type,return-value]
            page=lambda controller: FakePage(log, fail=True),
        )

    assert log[-1] == "close"


def test_a_config_that_cannot_load_opens_a_degraded_session(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps({"wica": {}, "game": {}, "vision": {}}), encoding="utf-8"
    )

    controller = open_controller(str(path))
    try:
        assert isinstance(controller, GameController)
        assert controller.session is None
        assert "unknown section" in controller.snapshot().missing[0]
    finally:
        controller.close()


def test_config_is_required(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main([])

    assert "--config" in capsys.readouterr().err
