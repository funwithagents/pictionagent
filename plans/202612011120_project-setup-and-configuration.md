# Project setup and configuration

**Status:** Done

Implements `specs/project.md` (the dependencies, extras and entry point added to it) and `specs/configuration.md` (the whole spec). Delivers a package that installs with its sibling dependencies and a loader that turns a config file into typed objects. Leaves out everything that runs: no controller, no page, and the `pictionagent` command points at a `main` that only loads the config and says so.

## Scope

- `pyproject.toml` — runtime dependencies, `[tool.uv.sources]`, extras, the `pictionagent` script, package data for `persona/*.md`
- `src/pictionagent/config.py` — `GameConfig`, `PictionagentConfig`, `load_config`
- `src/pictionagent/app.py` — a first `main()` taking `--config`, loading it and exiting; replaced in the page-and-app plan
- `tests/test_config.py` — functional tests for the loader
- `AGENTS.md` — project-map rows for `config.py` and `app.py`
- `.gitignore` — `*.local.json`

## Steps

1. **Dependencies.** Add `wica-interaction` as a runtime dependency, with `[tool.uv.sources]` pointing it and the libraries behind it (`wica`, `asr-engine`, `tts-engine`, `reachy-mini-bridge`) at their GitHub repositories on `main`, as WICA Interaction's own `pyproject.toml` does. Add the drawing generator's: `huggingface_hub`, `opencv-python-headless`, `numpy`, `pillow`. Settle the open question of `specs/project.md` here: use the GitHub sources unless the lock cannot be solved, and record the choice in the spec.
2. **Extras.** Declare `voice`, `audio-processing`, `reachy`, `reachy-sim`, and one extra per agent, speech-recognition and voice provider, each mirroring WICA Interaction's extra of the same role. Add to the dev group what the fast tests need (the WICA provider used by its fake model, if any).
3. **Entry point.** `[project.scripts] pictionagent = "pictionagent.app:main"`.
4. **`GameConfig`.** A frozen dataclass with the five fields of the `game` section and a `from_dict` that applies the defaults and refuses an unknown field, a wrong type or an out-of-range value, each with a `ValueError` naming the field. Declare the fields once (name, type, default, bounds) so the checks are data-driven.
5. **`load_config(path)`.** In the spec's order: read and parse the file (reuse `wica_interaction.config.read_config_file`), unknown section, missing required section, the three rules across sections, then each section through its owner's `from_dict`. Relative paths resolve against the file's directory.
6. **The body.** Build WICA Interaction's `ReachyConfig` or `ComputerConfig` from the sections, without calling its loaders.
7. **Verify the open question of `specs/configuration.md`:** whether a `ComputerConfig` can be built for a file with `tts` and no `asr`. If its `AppConfig` cannot hold an absent speech-recognition config cleanly, add the rule "`tts` needs `asr`" to the loader and to the spec's table, and remove the open question.
8. **The first `main()`**: parse `--config`, call `load_config`, print which sections are on. A `ValueError` prints the message and exits non-zero.
9. **Project map.** Add the two modules' rows to `AGENTS.md`.

## Tests

`tests/test_config.py`, each on files written to `tmp_path`:

- the smallest valid file loads, with every `game` field at its default and `asr` and `body` absent;
- a missing file, invalid JSON and a non-object document each raise `ValueError` naming the path;
- an unknown section, a missing `wica`, a missing `game` each raise, naming the section;
- each rule across sections raises with its message; a file respecting them loads;
- `reachy` gives a `ReachyConfig` body, `tts` a `ComputerConfig` body carrying `audio_processing` when present, neither gives `None`;
- a section set to `null` is the same as absent;
- each `game` field: its default, a valid value, and each way it can be wrong; an unknown field;
- a relative `system_prompt_file` resolves against the config file's directory;
- a file loads with every key variable unset.

## Verification

`uv sync --dev`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`, `uv run pytest`. `uv run pictionagent --config <a valid file>` prints the sections. Then set `specs/configuration.md` to `Implemented`; `specs/project.md` stays `Updated`: it returns to `Implemented` at the end of the page-and-app plan, once the package data, the host character and the example configs it names all exist.
