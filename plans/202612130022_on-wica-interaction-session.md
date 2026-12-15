# The game as a capability on WICA Interaction's session

**Status:** Done

Implements `specs/capability.md` and the specs it updates (`configuration.md`, `persona.md`, `world.md`, `session.md`, `page.md`, `app.md`, `e2e.md`, `testing.md`): the game becomes one WICA Interaction capability, `GameCapability`, on WICA Interaction's `Session`, and the config file holds the `game` section next to a WICA Interaction config under `wica_interaction`. Pictionagent's own lifecycle, its capabilities record, its persona assembly for what other capabilities teach, and `player_utterance` go. The game, the drawing, the board and the page's layout do not change. WICA Interaction was pinned to the branch of its pull request #51 until it merged; the pin is back on `main`.

## Scope

- `pyproject.toml`, `uv.lock`: WICA Interaction and WICA at their `main` (WICA Interaction at its `capability-as-package` branch until its #51 merged).
- `src/pictionagent/config.py`: `PictionagentConfig` (`game`, `wica_interaction`, `fallback`) with `from_dict`, `from_json`, `from_json_file`; the old sections, rules and `load_config` go.
- `src/pictionagent/world.py`: `PLAYER_UTTERANCE` goes; `register_world` and `seed_world` become `game_entries()`, the listener and the seed moving to the capability's producer.
- `src/pictionagent/capability.py`: new. `GameCapability`, `GameProducer`, `Setup`.
- `src/pictionagent/persona.py`, `persona/*.md`: `game_instructions(setup, grace_seconds=…, celebrates=…)`; `speaking_aloud.md` keeps only "Let yourself finish"; `hearing_typed.md` always; `reachy.md` refers to the robot's own sections.
- `src/pictionagent/capabilities.py`: removed.
- `src/pictionagent/controller.py`: rewritten on `Session`: the body and its fallback, the config's capabilities built through their classes, the agent, the text voice, the game, the page; the snapshot from the capabilities.
- `src/pictionagent/conversation.py`: the hook tries the capabilities' entry labels; `LastLines` follows `speech_input` and `typed_input`.
- `src/pictionagent/page.py`: the panels from `controller.hears_speech` and `controller.body`.
- `src/pictionagent/app.py`: `PictionagentConfig.from_json_file`.
- `config.*.example.json`, `tests-e2e/configs/*.json`: the new shape.
- `tests/`: `fakes.py` (the fake body providing `Capability` objects), `host.py` (reads `speech_input` and `typed_input`), `test_config.py`, `test_capability.py` (new), `test_persona.py`, `test_world.py`, `test_controller.py`, `test_conversation.py`, `test_page.py`, `test_app.py`; `test_capabilities.py` removed.
- `tests-e2e/`: the conftest loads through `from_json_file`; the scenarios and the input log read `speech_input` and `typed_input`.
- Specs, `AGENTS.md`'s map, the indexes.

## Steps

1. The pin and the lock.
2. `config.py` and its tests, the example and end-to-end configs.
3. `world.py`: the entries as `InputEntry`; `persona.py` and the fragments; `capability.py`; their tests.
4. `controller.py` on `Session`, each activated definition prepared before its body is entered, no engine factory of its own (the tests' `hearing` is a subclass carrying a fake one); `conversation.py`; `page.py`; `app.py`.
5. The fakes, the reactive host, the controller's whole rounds and the other tests.
6. The end-to-end tier's conftest, scenarios and support.
7. The project map, statuses.

## Verification

`uv run ruff check .`, `uv run ruff format .`, `uv run pyright`, `uv run pytest`, then the live tier's typed setup (`uv run pytest tests-e2e/test_computer_typed.py`). The spoken and robot setups need a virtual audio cable, an unlocked screen and the simulator: they run in CI on `main`, and by hand. Mark this plan `Done` (here and in [_index.md](_index.md)), and the specs `Implemented`, once all that can run passes.
