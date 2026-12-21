---
code:
  - pyproject.toml
tests:
  - tests/test_project_map.py
  - tests/test_layout.py
---

# Project

**Status:** Implemented

## Purpose

Structure and tooling for the Pictionagent project itself: Python version, dependency/packaging management with `uv`, repo layout conventions, and development tooling.

## Decided

- **Python version:** 3.12+ minimum.
- **Package layout:** `src/` layout — `src/pictionagent/...` — not flat, to avoid accidentally importing an uninstalled package from the repo root.
- **Dependency/venv management:** `uv`. Dev tooling lives in the `dev` dependency group (`uv sync --dev`), not in runtime `dependencies`.
- **Linting/formatting:** `ruff`.
- **Testing:** `pytest`, in two physically-separated tiers — a fast, deterministic, no-network default run (`tests/`, the only tier `testpaths` collects) and an opt-in live tier (`tests-e2e/`) that calls real external services. Full strategy is specced in [testing.md](testing.md).
- **Type checking:** `pyright` (`standard` mode), a dev dependency run via `uv run pyright`. Config lives in `[tool.pyright]` in `pyproject.toml`, targeting `src`, `tests`, and `tests-e2e`, pinned to the `.venv`.
- **Repo shape:**
  - `src/pictionagent/` — the package, in two areas ("Layout", below).
  - `specs/` — pre-implementation design docs, one per concept (this folder).
  - `plans/` — implementation plans turning settled specs into buildable steps.
  - `tests/` at repo root, mirroring the `src/pictionagent/` module structure, subpackages included (`tests/capabilities/game/`, `tests/app/`).
  - `tests-e2e/` at repo root, for the live tier above — not collected by the default `pytest` run.

- **Layout: the capabilities apart from the app.** The package mirrors WICA Interaction's: what an agent is given lives apart from the app that assembles it, so the capabilities can later be installed into any WICA Interaction app.

  | Area | What it holds |
  |---|---|
  | `src/pictionagent/capabilities/game/` | The game, body-agnostic: `capability.py` (`GameCapability`, [capability.md](capability.md)), `world.py`, `commands.py`, `board.py`, `drawer.py`, `drawing_generator.py`, `config.py` (the `game` section, `GameConfig`), `instructions.py` and its fragments `instructions/*.md` ([persona.md](persona.md)) |
  | `src/pictionagent/app/` | The app: `main.py` (the command), `config.py` (the file, `PictionagentConfig`), `controller.py`, `page.py`, `conversation.py`, `text_voice.py` and its section `speaking_text.md` |

- **Import rules**, checked by `tests/test_layout.py` over each module's imports:
  - a capability imports nothing of the app (`pictionagent.app`), nor of another capability of the package;
  - a capability imports nothing of WICA Interaction's app (`wica_interaction.app`) or bodies (`wica_interaction.embodiments`), nor a robot's libraries (`reachy_mini_bridge`, `reachy_mini`, `naoqi_bridge`, `qi`): it imports on a base install, and what it reads of a body comes through WICA Interaction's core or a protocol of its own;
  - the app imports anything, but names no body type: it builds whatever body the config describes, and what is said of one body is in that body's part of the persona ([persona.md](persona.md), "The body's part").
- **The body parts of the persona** live at the repository root, next to the character: `prompts/<body>.md`, named by the body's definition in a config.
- **Fragments ship as package data**, each next to the code that reads it. The example configs and the default host character (`prompts/host.md`) live at the repository root.
- **One entry point:** the `pictionagent` command, `pictionagent.app.main:main` ([app.md](app.md)).
- **Nothing is re-exported for the old paths.** The package has no outside user; the move is one change.
- **Runtime dependencies.** The base install plays the smallest game (typed guesses, the host's lines on the page):
  - `wica-interaction`, for the embodiment protocol, the two embodiments and the ASR bridge; it brings WICA with its Gradio panels and `asr-engine`;
  - the drawing generator's own: `huggingface_hub`, `opencv-python-headless`, `numpy`, `pillow`.
- **Extras**, so a deployment installs only what its config uses; a missing one shows as a line on the page's banner, not a crash:
  - `audio-processing`, `reachy`, `reachy-sim`, `naoqi`, `naoqi-sim` (the computer needs none of its own, and a voice is installed by its provider's extra), each mirroring WICA Interaction's extra of the same name; the dev group installs every one;
  - one per agent provider, one per speech-recognition provider, one per voice provider, each mirroring the extra of the library that owns it.
- **Sibling sources.** WICA Interaction and the libraries behind it (WICA, `asr-engine`, `tts-engine`, `reachy-mini-bridge`, `naoqi-bridge`, `vision-modules`) are first-party packages installed from the `main` branch of their GitHub repositories, each declared under `[tool.uv.sources]`: uv does not inherit a dependency's own sources. The `pytorch-cpu` index and the PyGObject metadata are mirrored from WICA Interaction's `pyproject.toml` for the same reasons.
- **The Hub client.** WICA's Hugging Face provider, and the drawing generator, need `huggingface-hub` 2.5 or later: the first client the Hub router still accepts for a named provider such as Cerebras. `reachy-mini` caps the client below 2, so `[tool.uv] override-dependencies` lifts the cap, as WICA Interaction does. A dependency's overrides are not inherited, so it is declared here too; drop it once `reachy-mini` accepts the 2.x client.
- **Two bridges, one `websockets`.** `reachy-mini` caps `websockets` below 16, and `naoqi-bridge` requires 17.2 or later; an override takes `naoqi-bridge`'s, as WICA Interaction does. Drop it once `reachy-mini` accepts 17.
- **Two simulators, one MuJoCo.** naoqi-sim's viewer needs MuJoCo 3.15 or later, which `reachy-mini-bridge` accepts from its `main` on: both simulators install in one environment, as in WICA Interaction's.

## Open questions

- **The game as an entry point.** `game` defined by a config, declared under WICA Interaction's `wica_interaction.capabilities` group, so another app activates it by name: the next step. It still needs WICA Interaction to hand a capability the World when it is built.

- **Unused weight.** Depending on WICA Interaction installs what its own app needs and this one does not (its vision library, its tracing SDK). Harmless; it goes away if WICA Interaction is split into smaller pieces.
- **Local co-development.** The sources point at GitHub, so a change in WICA Interaction reaches this app once it is on its `main` and `uv lock --upgrade-package` is run. Pointing at a local checkout (an editable path source) is a one-line change for a session that changes both.
