# WICA Interaction's mutable mic

**Status:** Done

Implements the update to `specs/session.md` ("Muting the microphone") that follows WICA Interaction's mute (`da82dd6`, #43): the `MutableMic` it now ships is the one this app wrote first. Delivers the same mute over WICA Interaction's class, this app's copy removed. Leaves the controller's verb, the snapshot and the page's button as they are: they are this app's.

## Scope

- `uv.lock` — WICA Interaction at `26f2607` (from `3c0f251`: the mute, then CI only; no dependency change)
- `src/pictionagent/mic.py`, `tests/test_mic.py` — removed; WICA Interaction carries the class and its tests
- `src/pictionagent/controller.py` — `MutableMic` and `listens_through` from WICA Interaction; `build_asr_engine` opens the device at the format the engine would have, a config's `audio_source.audio_format` included
- `specs/session.md`, `specs/_overview.md`, `AGENTS.md` — the mic is WICA Interaction's; `mic.py` out of the maps and the frontmatter

## Steps

1. Upgrade the lock to WICA Interaction `26f2607`.
2. Import `MutableMic` from `wica_interaction.mic` and `listens_through` from `wica_interaction.system`; delete `mic.py` and its tests.
3. `build_asr_engine` follows WICA Interaction's private builder: the device format is each field of `audio_source.audio_format` the config sets, else the module's, handed to `use` with the capture; when it differs from the engine's, the engine is built again over the mic declaring it; `mic.encoding` is set last. It stays this app's: WICA Interaction's builder is private to its app.
4. The spec, the overview and the module map.

## Verification

Lint, type check, the fast tier; the real engine over the new mic; the spoken end-to-end rounds.

**Result (2026-12-03):** lint and type check clean; 282 fast tests pass. The real engine built over `wica_interaction.mic.MutableMic` on `config.computer-voice.example.json` captures the default device and gives all-zero chunks of the same length once muted. `tests-e2e/test_computer_spoken.py` passes its three rounds (BlackHole 2ch). Not run: the robot, and the button in a browser (unchanged).
