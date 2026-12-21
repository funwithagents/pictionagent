# Live tier shared fixtures (specs/e2e.md, "Layout").
#
# This tier is NOT collected by the default `uv run pytest` (testpaths = ["tests"]); run it
# explicitly with `uv run pytest tests-e2e`. One fixture per setup builds a real GameController
# from its committed config — only the drawing generator replaced — with the run's devices filled
# in, starts it, yields it with its player, and closes it whatever happens. A failed round writes
# its evidence next to the test's tmp_path.
#
# The robot's setup runs on the MuJoCo simulator through reachy-mini-bridge's pytest plugin. The
# plugin is loaded, and the sim spawned or borrowed, only when the run opts in with
# PICTIONAGENT_E2E_REACHY=1: a simulator is a shared resource on a developer's machine.
#
# The Nao's setup runs on naoqi-sim, Aldebaran's NAOqi in Docker, which naoqi-bridge's harness
# starts once per run (NAOQI_E2E_SIM_VERSION: 2.1, the default, or 2.8 for a Nao), opted in with
# PICTIONAGENT_E2E_NAOQI=1. The player's voice is played into the sim's own microphone.

from __future__ import annotations

import json
import os
import time
import urllib.request
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from player import Player, SimPlayer, SpokenPlayer, TypedPlayer
from scenarios import E2E
from support import (
    PLAYER_INPUTS,
    InputLog,
    echo_device,
    fixed_generate,
    issued,
    missing,
    require_device,
    require_env,
)
from wica.testing import TestRun

from pictionagent.app.config import PictionagentConfig
from pictionagent.app.controller import GameController

CONFIGS = Path(__file__).resolve().parent / "configs"
REACHY_OPT_IN = "PICTIONAGENT_E2E_REACHY"
NAOQI_OPT_IN = "PICTIONAGENT_E2E_NAOQI"


def pytest_configure(config: pytest.Config) -> None:
    """With the robot opted in: give the sim the cable before the harness spawns it, then load the
    harness's plugin (a conftest below the rootdir cannot declare `pytest_plugins`)."""
    if os.environ.get(REACHY_OPT_IN) != "1":
        return
    mic = os.environ.get("WICA_E2E_MIC_DEVICE")
    speaker = os.environ.get("WICA_E2E_SPEAKER_DEVICE")
    if mic:
        os.environ.setdefault("REACHY_MINI_E2E_AUDIO_INPUT", mic)
    if speaker:
        os.environ.setdefault("REACHY_MINI_E2E_AUDIO_OUTPUT", speaker)
    config.pluginmanager.import_plugin("reachy_mini_bridge.testing.fixtures")


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[None]) -> Any:
    report = yield
    if report.when == "call":
        item.stash[_FAILED] = report.failed
    return report


_FAILED = pytest.StashKey[bool]()


# --- Devices and keys -----------------------------------------------------------------------------


def _devices() -> tuple[str, str, str | None, str | None]:
    """The cable's recording end (the host's mic), its playing end (the player's voice), the host's
    speaker (None: the default output) and the echo device (None: no echo)."""
    mic = require_device(require_env("WICA_E2E_MIC_DEVICE"), "input")
    voice = require_device(
        os.environ.get("WICA_E2E_PERSON_VOICE_DEVICE") or mic, "output"
    )
    speaker = os.environ.get("WICA_E2E_SPEAKER_DEVICE") or None
    if speaker is not None:
        require_device(speaker, "output")
    echo = echo_device(speaker)
    if echo is not None:
        require_device(echo, "input")
    return mic, voice, speaker, echo


def _fill(name: str, values: dict[str, Any], out: Path) -> str:
    """The committed config *name* with *values* set (dotted paths), its persona paths made
    absolute (the character's, and each body's part), written to *out*."""
    path = CONFIGS / name
    data = json.loads(path.read_text())
    section = data["wica_interaction"]
    section["persona_file"] = str((path.parent / section["persona_file"]).resolve())
    for body in section.get("embodiments", {}).values():
        if "persona_file" in body:
            body["persona_file"] = str((path.parent / body["persona_file"]).resolve())
    for dotted, value in values.items():
        *parents, leaf = dotted.split(".")
        node = data
        for part in parents:
            node = node.setdefault(part, {})
        node[leaf] = value
    out.write_text(json.dumps(data, indent=2))
    return str(out)


# --- One running round ----------------------------------------------------------------------------


def _evidence(e2e: E2E, out: Path) -> None:
    """What a failed round is read from (specs/e2e.md, "Evidence on failure")."""
    transcript = e2e.controller.transcript
    conversation = transcript.snapshot().conversation if transcript is not None else []
    view = e2e.controller.snapshot()
    (out / "evidence.json").write_text(
        json.dumps(
            {
                "said": getattr(e2e.player, "said", []),
                "utterances": [repr(u) for u in e2e.utterances.delivered()],
                "commands": [[name, repr(args)] for name, args in issued(e2e.run)],
                "conversation": conversation,
                "snapshot": repr(view),
                "missing": list(view.missing),
            },
            indent=2,
            default=repr,
        )
    )
    e2e.run.report().write(out / "report.md")


def _running(
    request: pytest.FixtureRequest,
    config_path: str,
    make_player: Callable[[GameController], Player],
    out: Path,
    *,
    body_factory: Any = None,
    arrive: Callable[[E2E], None] | None = None,
) -> Iterator[E2E]:
    config = PictionagentConfig.from_json_file(config_path)
    kwargs: dict[str, Any] = {"generate": fixed_generate}
    if body_factory is not None:
        kwargs["body_factory"] = body_factory
    controller = GameController(config, **kwargs)
    player: Player | None = None
    run: TestRun | None = None
    try:
        session = controller.session
        assert session is not None and session.wica is not None, controller.missing
        assert controller.world is not None, controller.missing
        run = TestRun(session.wica, scenario=request.node.name)
        utterances = InputLog(controller.world, *PLAYER_INPUTS)
        player = make_player(controller)
        controller.start()
        e2e = E2E(
            controller=controller,
            run=run,
            player=player,
            utterances=utterances,
            drawing_s=len(fixed_generate("").points)
            * config.game.segment_delay_ms
            / 1000,
            arrive=arrive,
        )
        try:
            yield e2e
        finally:
            if request.node.stash.get(_FAILED, False):
                _evidence(e2e, out)
                print(f"\nevidence: {out}")
    finally:
        if run is not None:
            run.close()
        if player is not None:
            player.close()
        controller.close()


@pytest.fixture
def computer_typed(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[E2E]:
    """The computer, typed: no voice, typed lines."""
    require_env("WICA_ANTHROPIC_API_KEY")
    yield from _running(
        request, str(CONFIGS / "computer-typed.json"), TypedPlayer, tmp_path
    )


@pytest.fixture
def computer_spoken(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[E2E]:
    """The computer, spoken: the cable as the host's mic, its voice on the speaker device, echo
    cancellation on when the room plays the host's voice back."""
    require_env("WICA_ANTHROPIC_API_KEY")
    require_env("DEEPGRAM_API_KEY")
    mic, voice, speaker, echo = _devices()
    values: dict[str, Any] = {
        "wica_interaction.embodiments.computer.config.microphone.device": mic,
        "wica_interaction.embodiments.computer.config.speaker.device": speaker,
    }
    if echo is not None:
        values["wica_interaction.embodiments.computer.config.audio_processing"] = {
            "echo_cancellation": {"enabled": True, "stream_delay_ms": 50}
        }
    path = _fill("computer-spoken.json", values, tmp_path / "config.json")
    yield from _running(
        request, path, lambda _controller: SpokenPlayer(voice, echo), tmp_path
    )


# Where the player stands in front of the robot (x ahead, y left, z up; metres from its base): about
# 0.65 m from the camera, well outside its personal space, inside its face detector's range. The
# portrait is the first of the pool the bridge's harness puts, hidden, in every scene it spawns.
PLAYER_POSITION = (0.70, 0.0, 0.20)
PLAYER_PORTRAIT = "face_1"
SEEN_S = 20.0


def _arrival(scene: Any) -> Callable[[E2E], None]:
    """The player stepping in front of the robot: the portrait spawned, then the arrival checked to
    reach the World (the robot's `person_event`) before anyone speaks. What the host does about it —
    greet, follow with its head — is its own choice, and is not asserted."""

    def arrive(e2e: E2E) -> None:
        world = e2e.controller.world
        assert world is not None
        assert world.is_registered("person_event"), "the robot does not see people"
        seen = InputLog(world, "person_event")
        started = time.monotonic()
        scene.spawn(PLAYER_POSITION, name=PLAYER_PORTRAIT)
        arrived = seen.wait_for(
            lambda value: any(getattr(c, "kind", None) == "arrived" for c in value),
            within=SEEN_S,
            after=started,
        )
        assert arrived is not None, (
            f"the robot never saw the player arrive: {seen.delivered()}"
        )
        e2e.run.note(f"the player arrived: {arrived!r}")

    return arrive


@pytest.fixture
def reachy(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[E2E]:
    """The robot setup, on the simulator, opted in with PICTIONAGENT_E2E_REACHY=1. The player
    stands in front of the robot before each round. No echo: the real robot cancels it in
    hardware, which the sim does not have."""
    if os.environ.get(REACHY_OPT_IN) != "1":
        pytest.skip(
            f"the robot setup runs on the simulator: set {REACHY_OPT_IN}=1 to run it"
        )
    require_env("WICA_ANTHROPIC_API_KEY")
    require_env("DEEPGRAM_API_KEY")
    mic, voice, _speaker, _echo = _devices()
    from reachy_mini_bridge.testing import robot_options

    host, port = request.getfixturevalue("live_daemon")
    with urllib.request.urlopen(
        f"http://{host}:{port}/api/bridge/daemon", timeout=10
    ) as answer:
        report = json.load(answer)
    heard = (report.get("audio") or {}).get("input_device")
    if heard != mic:
        pytest.fail(
            f"the sim's daemon listens on {heard!r}, not the cable {mic!r}: stop it and let "
            "the run spawn its own",
            pytrace=False,
        )
    scene = request.getfixturevalue("sim_scene")
    if scene is None:
        missing("the simulator has no scene to put the player in")
    scene.clear()
    path = _fill(
        "reachy.json",
        {"wica_interaction.embodiments.reachy.config.robot": robot_options(host, port)},
        tmp_path / "config.json",
    )
    try:
        yield from _running(
            request,
            path,
            lambda _controller: SpokenPlayer(voice),
            tmp_path,
            arrive=_arrival(scene),
        )
    finally:
        scene.clear()


# --- The Nao, on naoqi-sim ------------------------------------------------------------------------

# Where the player stands in front of a Nao (x ahead, y left, z up; metres, in the robot's frame):
# a face prop NAOqi's own perception detects, where the Nao's camera looks whether it crouches or
# stands (WICA Interaction's live tier measured it).
NAO_PLAYER_POSITION = (1.0, 0.0, 0.45)


def _nao_arrival(props: Any) -> Callable[[E2E], None]:
    """The player stepping in front of the Nao: a face prop spawned, then the arrival checked to
    reach the World (the robot's `person_event`) before anyone speaks."""

    def arrive(e2e: E2E) -> None:
        world = e2e.controller.world
        assert world is not None
        assert world.is_registered("person_event"), "the robot does not see people"
        seen = InputLog(world, "person_event")
        started = time.monotonic()
        props.spawn("face", NAO_PLAYER_POSITION, frame="robot")
        arrived = seen.wait_for(
            lambda value: any(getattr(c, "kind", None) == "arrived" for c in value),
            within=SEEN_S,
            after=started,
        )
        assert arrived is not None, (
            f"the robot never saw the player arrive: {seen.delivered()}"
        )
        e2e.run.note(f"the player arrived: {arrived!r}")

    return arrive


@pytest.fixture(scope="session")
def naoqi_target() -> Iterator[Any]:
    """The run's naoqi-sim, from naoqi-bridge's harness: started once, owned by the session, and
    probed for what it can do. Without Docker, its images or the `naoqi-sim` extra, the rounds
    skip, saying why."""
    if os.environ.get(NAOQI_OPT_IN) != "1":
        pytest.skip(f"the Nao setup runs on naoqi-sim: set {NAOQI_OPT_IN}=1 to run it")
    from naoqi_bridge.testing.target import live_settings, open_target

    with open_target(live_settings()) as target:
        yield target


@pytest.fixture
def nao(
    request: pytest.FixtureRequest, naoqi_target: Any, tmp_path: Path
) -> Iterator[E2E]:
    """The Nao setup on the run's naoqi-sim, borrowed by the app's own bridge: the player's voice
    played into the sim's microphone, a face prop as the player in front of it."""
    require_env("WICA_ANTHROPIC_API_KEY")
    require_env("DEEPGRAM_API_KEY")
    from naoqi_bridge.testing import live_bridge_dict, requires_caps

    requires_caps(naoqi_target, "sim", "audio_inject", "camera", "face_props")
    if naoqi_target.robot != "nao":
        missing(
            f"the Nao's rounds need a Nao, and this sim runs a {naoqi_target.robot}"
        )
    sim = naoqi_target.sim
    assert sim is not None  # audio_inject: the session's own sim
    # What the file activates, the bridge's config runs: the microphone, the top camera, people.
    bridge = live_bridge_dict(
        {"audio": {"enabled": True}, "cameras": {"top": {"enabled": True}}}
    )
    bridge["perception"] = {"people": {"enabled": True}}
    bridge["state"] = {"restore_at_stop": False}
    path = _fill(
        "nao.json",
        {"wica_interaction.embodiments.nao.config.bridge": bridge},
        tmp_path / "config.json",
    )
    sim.props.clear()
    try:
        yield from _running(
            request,
            path,
            lambda _controller: SimPlayer(sim.fake_audio),
            tmp_path,
            arrive=_nao_arrival(sim.props),
        )
    finally:
        sim.props.clear()
