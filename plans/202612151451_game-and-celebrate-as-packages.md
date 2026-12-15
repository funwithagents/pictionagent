# The game and the celebration as packages of their own

**Status:** Todo

Implements `specs/celebrate.md` (new), the "Layout" of `specs/project.md`, and the specs updated with them (`capability.md`, `commands.md`, `persona.md`, `session.md`, `game.md`, `configuration.md`, `world.md`, `drawing.md`, `page.md`, `app.md`, `testing.md`). The package splits into the capabilities and the app: `capabilities/game/`, body-agnostic, and `capabilities/celebrate/`, a capability bound to the robot that plays its emotions through the bridge, neither importing the app nor each other; the app in `app/` still builds both in code. The game loses `play_emotion` and `Setup.acts`. Not in this plan: the game or `celebrate` defined by a config and found by entry point, the World handed at build, the page's panels (the next steps of moving the game out of its app).

## Scope

- `src/pictionagent/capabilities/game/`: `capability.py`, `world.py`, `commands.py` (without `build_celebrate`, `PlayEmotion`, `PLAY_EMOTION_COMMAND`), `board.py`, `drawer.py`, `drawing_generator.py`, `config.py` (`GameConfig` and the `game` section's validation), `instructions.py` (`Setup` without `acts`, `game_instructions`, from `persona.py`) and `instructions/*.md` (`game_rules`, `speaking_aloud`, `hearing_speech`, `hearing_typed`, `reachy` without its `acts` block).
- `src/pictionagent/capabilities/celebrate/`: `capability.py` (`EmotionPlayer`, `CelebrateCapability`), `celebrate.md` (the former `acts` block, under its own heading).
- `src/pictionagent/app/`: `main.py` (from `app.py`), `config.py` (`PictionagentConfig`, the loaders, the fallback), `controller.py` (builds `celebrate` and adds it to the body, then to the session; no `_play_emotion`), `page.py`, `conversation.py`, `text_voice.py` and `speaking_text.md` (from `persona.py`).
- `src/pictionagent/{app,board,capability,commands,config,controller,conversation,drawer,drawing_generator,page,persona,world}.py`, `src/pictionagent/persona/`: removed (moved).
- `pyproject.toml`: the script `pictionagent.app.main:main`; package data for the fragments at their new places.
- `tests/`: the tests moved to mirror the package (`tests/capabilities/game/`, `tests/app/`); `tests/capabilities/celebrate/test_capability.py` new; `tests/test_layout.py` new; `tests/fakes.py` (the fake robot gets a `bridge`); `tests/test_project_map.py` reading the package recursively.
- `tests-e2e/`: imports at their new paths.
- `AGENTS.md`: the project map, one row per module at its new path.
- `specs/`: statuses back to `Implemented` (here and in `_index.md`), `celebrate.md` to `Implemented`.

## Steps

1. **Move, unchanged.** `git mv` each module to its place, the fragments with them; fix every import in `src/`, `tests/`, `tests-e2e/`; the script path; package data. `tests/` moved to mirror. `ruff`, `pyright`, `pytest` green with no behaviour changed.
2. **Split what straddles.** `config.py` into the game's `GameConfig` and the app's `PictionagentConfig`; `persona.py` into the game's `instructions.py` and the app's `text_voice.py`.
3. **`celebrate`.** `CelebrateCapability` over an `EmotionPlayer`, with the rotation and the skipping of `build_celebrate`, a refusal read from the exception it raises, `requires=("robot_control",)`, `embodiment = "reachy"`, `celebrate.md` as its section. Its tests over a fake player and in a `Session` with and without `robot_control`.
4. **The game without the body.** `GameCapability` loses `play_emotion`; `Setup` loses `acts`; `reachy.md` loses its `acts` block; `build_celebrate` and its types go. The instructions' tests: no setup names `celebrate` or `play_emotion`.
5. **The controller.** On the robot with `robot_control` added, `CelebrateCapability(session.embodiment.bridge, game.celebration_emotions)`, `add_capability` on the body, then `session.add`, before the text voice and the game. `_play_emotion` goes. The fake robot body gets a fake bridge; the controller's tests: a guessed round on the robot celebrates through it; the prompt holds `celebrate`'s section after `hearing`'s and before the game's; no `celebrate` on the computer or without `robot_control`.
6. **The import rules.** `tests/test_layout.py`: from each module's imports (`ast`), a capability imports nothing of `pictionagent.app`, of the other capability, of `wica_interaction.app`, `wica_interaction.embodiments`, `reachy_mini_bridge` or `reachy_mini`.
7. **The map.** `test_project_map.py` reads modules recursively and compares paths, not bare names; `AGENTS.md`'s map rewritten.
8. **Statuses.** Every spec above to `Implemented`, this plan to `Done`, in both places.

## Verification

`uv run ruff check .`, `uv run ruff format .`, `uv run pyright`, `uv run pytest`. The live tier by CI's manual dispatch (the three setups): a robot round still celebrates, now through `celebrate`'s own capability.
