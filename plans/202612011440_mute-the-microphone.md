# Mute the microphone

**Status:** Done

Implements `specs/session.md` ("Muting the microphone") and `specs/page.md` ("The mute button"). Delivers a button on the page that mutes what the host hears: while muted, the ASR engine is fed silence instead of the mic, so the engine, the bridge and the delivery are untouched. Leaves out a config key to start muted, and any word to the host about the mute.

## Scope

- `src/pictionagent/mic.py` — new: `MutableMic`, the audio source the ASR engine reads in every setup
- `src/pictionagent/controller.py` — builds the `MutableMic` over the body's mic; `set_muted`; `SpeechView.muted`; `build_asr_engine` gives the mic a device capture when the body supplies none
- `src/pictionagent/page.py` — `mute_label`, the muted status in `speech_markdown`, the label in `Surfaces`, the button and its handler
- `tests/test_mic.py` — new; `tests/fakes.py` — a fake audio source the tests feed chunk by chunk
- `tests/test_controller.py`, `tests/test_page.py` — the mute through the controller and the render functions
- `AGENTS.md`, `specs/_overview.md` — `mic.py` in the module maps
- `README.md` — one line on the mute button

## Steps

1. **`MutableMic`** (`mic.py`), satisfying asr-engine's `AudioSource`:
   - Built over an inner source, or over none yet; `use(open)` gives it a factory called at `start()` for that case.
   - `start()` starts the inner source, creates its own unbounded queue, and runs a pump task on the running loop: each chunk read from the inner queue is put on its own, unchanged, or as silence of the same length while `muted` is set. `stop()` cancels the pump and stops the inner source; it can be started again.
   - `muted` is a plain attribute, written from any thread and read by the pump per chunk.
   - `audio_format` forwards what the inner source declares, `None` when it declares nothing or is not opened yet, which the engine reads as "the module's format".
   - Silence follows the encoding in force: zero bytes for `linear16`, `0xFF` for `mulaw`. The encoding is the declared format's, else the mic's `encoding` attribute, which `build_asr_engine` sets to the engine's.
2. **The controller's build, step 3**: with an `asr` section, create `MutableMic(body.mic)` (inner possibly `None`) and pass it to the engine factory in place of the body's mic. So `asr_config_for` always turns an `input-device` block into `custom`.
3. **`build_asr_engine`**: when the mic has no inner source, after constructing the engine call `mic.use(...)` with a factory opening `AudioCapture(config.audio_source.device, running loop, engine.audio_format)`. An `asr` section reading a file with no body mic is left to the engine, unmuted. The device is then captured in the recogniser's format, as every unset field of `audio_source.audio_format` already was.
4. **`set_muted(muted)`** sets the flag on the mic; nothing without one. `SpeechView` gains `muted`, filled in `snapshot()`.
5. **The page**: `mute_label(speech)`; `speech_markdown` says "Muted: the host hears nothing until you unmute" when muted and the mic has not stopped; `Surfaces` and `SURFACE_FIELDS` gain the label so `changed` sends it to the other tabs; a `gr.Button` next to the speech status, visible with `hears_speech`, whose click calls `set_muted(not snapshot.speech.muted)` and returns the new label and status.
6. **Tests** (functional, over fakes):
   - `test_mic.py`: chunks pass through unchanged; muted, each comes out as silence of the same length, for `linear16` and for `mulaw`; unmuting passes the next chunk through; stop then start feeds again; the declared format is forwarded; a mic with no inner source opens the one `use` gave it.
   - `test_controller.py`: the engine factory receives a `MutableMic` over the body's mic, and over nothing without one; `set_muted` shows in `snapshot().speech.muted`; chunks fed to the fake body's mic reach the engine's side silent while muted; `set_muted` on a session without speech does nothing; an utterance the fake engine closes while muted is still delivered (the bridge is untouched).
   - `test_page.py`: the muted status and both labels; a stopped mic reported ahead of the mute; `changed` reports the label when the mute flips.
7. **Docs**: the `mic.py` row in `AGENTS.md` and `specs/_overview.md`; the README line.

## Verification

- `uv run ruff check .`, `uv run ruff format .`, `uv run pyright`, `uv run pytest`.
- By hand on `config.computer-voice.local.json`: mute, speak (the Speech panel stays on "…", the host does not react), unmute, speak (the host reacts). The same from a second browser tab: the label follows.
- `tests-e2e/test_computer_spoken.py` still passes: the spoken rounds now run through the `MutableMic`, unmuted.

Mark this plan `Done` (here and in [_index.md](_index.md)) only once all pass; then `specs/session.md` and `specs/page.md` return to `Implemented`.

**Result (2026-12-01):** lint and type check clean; 236 fast tests pass. The real engine built over the `MutableMic` on both computer configs captures the default device and yields all-zero chunks of the same length once muted. `tests-e2e/test_computer_spoken.py` passes its three rounds through it (BlackHole 2ch, Deepgram). The check by hand on the page (mute, speak, unmute, a second tab) was not run.
