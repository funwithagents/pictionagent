---
code:
  - pyproject.toml
tests:
  - tests/test_project_map.py
---

# Project

**Status:** Updated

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
  - `voice` (the computer's voice), `audio-processing`, `reachy`, `reachy-sim`;
  - one per agent provider, one per speech-recognition provider, one per voice provider, each mirroring the extra of the library that owns it.
- **Sibling sources.** WICA Interaction and the libraries behind it are first-party packages installed from their GitHub repositories, declared under `[tool.uv.sources]`.

## Open questions

- **Unused weight.** Depending on WICA Interaction installs what its own app needs and this one does not (its vision library, its tracing SDK). Harmless; it goes away if WICA Interaction is split into smaller pieces.
- **Local co-development.** Whether the sibling sources point at GitHub or at local checkouts while both repositories change together is to settle in the first plan.
