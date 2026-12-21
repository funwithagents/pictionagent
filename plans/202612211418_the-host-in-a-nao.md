# The host in a Nao: its config, its part of the persona, its live rounds

**Status:** Done

Implements the Nao in `specs/app.md` ("The example configs"), `specs/persona.md` ("The body's part"), `specs/celebrate.md`, `specs/project.md` (extras, sources, the two overrides), `specs/e2e.md` (the Nao setup) and `specs/ci.md` (`e2e-nao`). After the robot-agnostic app ([202612211409_robot-agnostic-app.md](202612211409_robot-agnostic-app.md)), the Nao needs no code: a config, its part of the persona, the extras that install its body, and a live tier that plays it. Not in this plan: the Pepper (its body part would hold, but it needs waking before it sees anyone, untested here), `touch`.

## Scope

- `pyproject.toml`, `uv.lock`: the `naoqi` and `naoqi-sim` extras in the dev group; `naoqi-bridge` as a git source; the `websockets>=17.2` override, as WICA Interaction's.
- `config.nao.example.json`: new, a Nao v6 in naoqi-sim (NAOqi 2.8) hearing the computer's microphone and seeing its webcam; the body's definition names `prompts/naoqi.md`.
- `prompts/naoqi.md`: new, the Nao's part: a humanoid robot (which one, `robot_control` says); `wake_up` once the players ask to play; the celebration with `play_reaction` (`Happy`, `Excited`, `Proud`, `Victory`); one body acting in order, a right guess in two turns.
- `tests-e2e/configs/nao.json`, `tests-e2e/test_nao.py`: new, the three rounds on the Nao.
- `tests-e2e/conftest.py`: the `naoqi_target` session fixture (naoqi-bridge's harness, opt-in with `PICTIONAGENT_E2E_NAOQI=1`), the `nao` fixture, the player's arrival as a face prop.
- `tests-e2e/player.py`: `SimPlayer`, the player's voice synthesized and played into the sim's fake microphone.
- `.github/workflows/ci.yml`: `e2e-nao`, WICA Interaction's `e2e-naoqi` for 2.8.
- `README.md`, `AGENTS.md`: the Nao setup, its live command.
- `.gitignore`: `MUJOCO_LOG.TXT`, which the simulators' viewer writes where the live tier runs, as WICA Interaction ignores it.
- `tests/app/test_main.py`, `tests/app/test_config.py`: the Nao's configs among the committed ones; a robot's example names a body part that exists, the computer's none.

## Steps

1. **Install.** The extras and the source; `uv lock` (the `websockets` override resolves `naoqi-bridge` against `reachy-mini`). The fast tier unchanged.
2. **The config and the body part.** `config.nao.example.json` loads with its part resolved and the computer as its fallback (the fast tier's example-config tests cover it, as they glob the templates).
3. **Live rounds.** The fixture, the player, the config and the test file; `guessed` walks `draw_item`, `play_reaction`, `end_round`. Run on naoqi-sim 2.8 locally.
4. **CI.** `e2e-nao` from WICA Interaction's job.
5. **Docs and statuses.** README, AGENTS.md; the specs back to `Implemented`, `ci.md` stays `Stable` (its plan is in progress), this plan `Done`.

## Verification

`uv run ruff check .`, `uv run ruff format .`, `uv run pyright`, `uv run pytest`; `PICTIONAGENT_E2E_NAOQI=1 NAOQI_E2E_SIM_VERSION=2.8 uv run pytest tests-e2e/test_nao.py`.
