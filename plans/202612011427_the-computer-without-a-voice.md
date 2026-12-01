# The computer without a voice

**Status:** Done

Implements the updates to `specs/configuration.md`, `specs/capabilities.md`, `specs/persona.md`, `specs/session.md`, `specs/page.md`, `specs/app.md` and `specs/e2e.md` that follow WICA Interaction's computer without a voice (`3c0f251`: `tts` optional, a text-only `say`). Delivers a session that always has a body: the robot, or the computer, spoken or not. Removes the bodyless "text" setup and this app's own text voice.

## Scope

- `pyproject.toml`, `uv.lock` — WICA Interaction at `3c0f251`
- `src/pictionagent/config.py` — `body` never `None`; `audio_processing` needs `asr` only
- `src/pictionagent/capabilities.py` — `voiced`: the computer speaks only with `tts`
- `src/pictionagent/controller.py` — the robot falls back to the computer without a voice; the computer's addendum left out; WICA Interaction's `TextVoice` when there is no body at all
- `src/pictionagent/text_voice.py`, `tests/test_text_voice.py` — removed
- `src/pictionagent/page.py` — the body panel for the robot only
- `config.computer.example.json` (typed), `config.computer-voice.example.json` (spoken); `config.text.example.json` removed
- `tests-e2e/`: `configs/computer-typed.json`, `configs/computer-spoken.json`, `test_computer_typed.py`, `test_computer_spoken.py` replace the text and computer files
- Tests, `README.md`, `AGENTS.md`

## Steps

1. Upgrade the lock to WICA Interaction `3c0f251`.
2. Loader: always a body config; a `ComputerConfig` with `tts_engine=None` without `tts`; the rule "`audio_processing` needs `asr`".
3. Capabilities: a `voiced` argument; `speaks_aloud` is `voiced` on an entered body.
4. Controller: build the computer without a voice when the robot cannot be entered; pass the body's addendum to the persona only for the robot; the fallback output when no body is entered at all is WICA Interaction's `TextVoice().say`. Remove `text_voice.py`.
5. Page: the body panel when `body` is `reachy`.
6. Examples, end-to-end configs and files renamed; README and AGENTS.md.

## Verification

Lint, type check, the fast tier; the end-to-end computer setups, typed and spoken, pass. Then the Updated specs return to `Implemented`.

**Result (2026-12-01):** 222 fast tests pass. The computer, typed (WICA Interaction's voiceless computer, Claude Haiku 5.5), and the computer, spoken (BlackHole 2ch, Deepgram, phonon), each pass their three rounds. `pictionagent --config` on the typed example serves the page with nothing missing.
