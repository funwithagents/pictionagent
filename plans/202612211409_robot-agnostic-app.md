# A robot-agnostic app: the celebration taught by the body's part of the persona

**Status:** Done

Implements `specs/celebrate.md` (rewritten) and the specs updated with it (`persona.md` "The body's part", `session.md` "Build", `capability.md` "The setup", `configuration.md`, `page.md`, `app.md`, `project.md` "Layout", `testing.md`, `e2e.md`). The app stops knowing any body type: `celebrate` and its package go, a robot celebrates with its own expressive Command as its part of the persona (`prompts/<body>.md`, named by the body's definition) teaches, the game's `Setup` reads `people` and `tracking` instead of "is a Reachy Mini", and WICA Interaction moves to its `main`, which brings the NAOqi body and the body's part of the persona. Not in this plan: a NAOqi config and its body part (the next plan), the game defined by a config.

## Scope

- `uv.lock`: WICA Interaction from `11bea62` to its `main`.
- `src/pictionagent/capabilities/celebrate/`: removed.
- `src/pictionagent/capabilities/game/instructions.py`: `Setup` without `robot`, with `follows`; `players_in_view.md` under `perceives`, its tracking paragraph under `follows`.
- `src/pictionagent/capabilities/game/instructions/reachy.md` → `players_in_view.md`: only the players the body sees; what the body is moves to `prompts/reachy.md`.
- `src/pictionagent/capabilities/game/config.py`: `celebration_emotions` gone, refused with a message pointing at the body's part.
- `src/pictionagent/app/controller.py`: no `_add_celebrate`, no `BodyKind`; `body` is the entered body's type name or `None`; `Setup(perceives, follows)` from the capabilities; `PageCapability(fallback=False)`.
- `src/pictionagent/app/page.py`: the body panel for any body but the computer.
- `prompts/reachy.md`: new, the Reachy Mini's part: the body, the celebration with `play_emotion`, one body acting in order.
- `config.reachy.example.json`, `tests-e2e/configs/reachy.json`: the robot's definition names `prompts/reachy.md`.
- `tests/`: `capabilities/celebrate/` removed; `fakes.py` (no fake bridge; `FakeBodyConfig.unavailable`; a body definition may carry a persona part); `app/test_controller.py`, `app/test_page.py`, `capabilities/game/test_instructions.py`, `test_capability.py`, `test_config.py`, `test_layout.py` (the NAOqi libraries forbidden too).
- `tests-e2e/scenarios.py`: on the robot, `play_emotion` before `end_round`.
- `AGENTS.md`, `README.md`: the map and the text without `celebrate`.

## Steps

1. **The lock.** `uv lock --upgrade-package wica-interaction`; `PageCapability(has_output=True)` becomes `PageCapability(fallback=False)`; `FakeBodyConfig` gains `unavailable`. Green as before.
2. **The game's setup.** `Setup(spoken, hears_speech, perceives, follows)`; `reachy.md` becomes `players_in_view.md`, kept under `perceives`, its following paragraph under `<!-- if follows -->`. The instructions' tests: each setup's fragments; no body type, no body Command named.
3. **The body's part.** `prompts/reachy.md` from the fragment's body lines and `celebrate.md`, naming `play_emotion` and the five short happy emotions; the robot's configs name it.
4. **No `celebrate`.** The package, its tests and `celebration_emotions` go (the key refused with its message); the controller drops `_add_celebrate` and `BodyKind`, `body` becomes the type name; the page's body panel reads `body != "computer"`. Controller tests: a body definition with a persona part has it after the character and before the capabilities' sections; nothing registers `celebrate`; a robot that cannot be entered loses its part with it.
5. **Import rules.** `tests/test_layout.py` forbids `naoqi_bridge` and `qi` too, and checks the one capability left.
6. **Live tier.** The robot's guessed round walks `draw_item`, `play_emotion`, `end_round`.
7. **The map and statuses.** `AGENTS.md`, `README.md`; every spec above to `Implemented`, this plan to `Done`, in both places.

## Verification

`uv run ruff check .`, `uv run ruff format .`, `uv run pyright`, `uv run pytest`. The live tier by CI's end-to-end jobs: the robot's guessed round celebrates with `play_emotion` before `end_round`.
