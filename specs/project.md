---
code:
  - pyproject.toml
tests:
  - tests/test_project_map.py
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
  - `src/pictionagent/` — the package, one module per core concept.
  - `specs/` — pre-implementation design docs, one per concept (this folder).
  - `plans/` — implementation plans turning settled specs into buildable steps.
  - `tests/` at repo root, mirroring the `src/pictionagent/` module structure.
  - `tests-e2e/` at repo root, for the live tier above — not collected by the default `pytest` run.

- **One flat package.** `src/pictionagent/` holds one module per concept and no subpackage. The persona fragments (`persona/*.md`) ship inside it as package data. The example configs and the default host character (`prompts/host.md`) live at the repository root.
- **One entry point:** the `pictionagent` command, `pictionagent.app:main` ([app.md](app.md)).
- **Runtime dependencies.** The base install plays the smallest game (typed guesses, the host's lines on the page):
  - `wica-interaction`, for the embodiment protocol, the two embodiments and the ASR bridge; it brings WICA with its Gradio panels and `asr-engine`;
  - the drawing generator's own: `huggingface_hub`, `opencv-python-headless`, `numpy`, `pillow`.
- **Extras**, so a deployment installs only what its config uses; a missing one shows as a line on the page's banner, not a crash:
  - `audio-processing`, `reachy`, `reachy-sim` (the computer needs none of its own, and a voice is installed by its provider's extra);
  - one per agent provider, one per speech-recognition provider, one per voice provider, each mirroring the extra of the library that owns it.
- **Sibling sources.** WICA Interaction and the libraries behind it (WICA, `asr-engine`, `tts-engine`, `reachy-mini-bridge`, `vision-modules`) are first-party packages installed from the `main` branch of their GitHub repositories, each declared under `[tool.uv.sources]`: uv does not inherit a dependency's own sources. The `pytorch-cpu` index and the PyGObject metadata are mirrored from WICA Interaction's `pyproject.toml` for the same reasons.
- **The Hub client.** WICA's Hugging Face provider, and the drawing generator, need `huggingface-hub` 2.5 or later: the first client the Hub router still accepts for a named provider such as Cerebras. `reachy-mini` caps the client below 2, so `[tool.uv] override-dependencies` lifts the cap, as WICA Interaction does. A dependency's overrides are not inherited, so it is declared here too; drop it once `reachy-mini` accepts the 2.x client.

## Open questions

- **Unused weight.** Depending on WICA Interaction installs what its own app needs and this one does not (its vision library, its tracing SDK). Harmless; it goes away if WICA Interaction is split into smaller pieces.
- **Local co-development.** The sources point at GitHub, so a change in WICA Interaction reaches this app once it is on its `main` and `uv lock --upgrade-package` is run. Pointing at a local checkout (an editable path source) is a one-line change for a session that changes both.
