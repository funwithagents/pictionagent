---
code:
  - .github/workflows/ci.yml
tests:
---

# Continuous integration

**Status:** Stable

## Purpose

The verification gate of [AGENTS.md](../AGENTS.md) — lint, format, type check, tests — runs on GitHub's hosted runners for every pull request and every push to `main`, so it is a machine's verdict on each change and not only a local command. The end-to-end tier ([e2e.md](e2e.md)), which pays live services per run, runs on pushes to `main` and by hand only. Like [testing.md](testing.md), this is a cross-cutting practice: nothing here ships in the package, and the one file that implements it is the workflow.

The model is WICA Interaction's CI (`wica-interaction/specs/ci.md`): the same runners, the same system packages for the robot SDK, the same virtual audio devices, the same shape of jobs.

## Decided

### The runners

- **GitHub-hosted runners, the free tier.** The repository is public, so every runner is free. No self-hosted runner.
- **Images pinned by name** — `ubuntu-24.04`, `macos-15`, `windows-2025` — never `*-latest`, so the system packages the jobs were validated against move only when a pin is bumped on purpose.
- **One Python**, 3.12: the floor of `requires-python`, the version `.python-version` names. uv installs it.
- **The fast tier on three platforms**: Linux x86_64, macOS on Apple silicon, Windows x86_64. It needs no device, no network and no key, so it runs the same on all three, and each is where that platform's install meets a real machine: the lock's environment markers, wheels, paths, clocks and the event loop.
- **The end-to-end jobs on Linux only.** Their audio devices are virtual there (below). macOS is the development machine, with BlackHole and the simulator's viewer ([e2e.md](e2e.md)); Windows would need VB-Audio's cable.

### System packages

Installed before the sync on Linux only:

- **The robot SDK.** Upstream `reachy-mini`, pulled through WICA Interaction and the bridge, depends on PyGObject on Linux, sdist-only in the locked range, which builds against the girepository and cairo headers; and on the system GStreamer: its introspection data and the base, good and bad plugin sets.
- **Audio.** `libportaudio2`, which `sounddevice` loads.
- **Echo cancellation.** `build-essential` and `cmake`: `aec-audio-processing` builds from source on Linux.

macOS and Windows need none: GStreamer comes with the `reachy-mini` wheels, and the audio packages ship wheels.

### The workflow

One file, `.github/workflows/ci.yml`. It triggers on `pull_request`, on `push` to `main` and on `workflow_dispatch`. The end-to-end jobs skip pull requests: each run calls the LLM (and, spoken, the ASR), so they run on `main` after a merge, and on any branch when started by hand from the Actions tab. One run per ref: a newer push cancels the older run.

| Job | Runners | What |
|---|---|---|
| `check` | `ubuntu-24.04` | `uv sync --locked`, then `ruff check .`, `ruff format --check .`, `pyright` |
| `fast-tier` | `ubuntu-24.04`, `macos-15`, `windows-2025` | `uv sync --locked`, then `pytest` |
| `e2e-computer-typed` | `ubuntu-24.04` | `pytest tests-e2e/test_computer_typed.py`: no device, the LLM key only |
| `e2e-computer-spoken` | `ubuntu-24.04` | The virtual cable, then `pytest tests-e2e/test_computer_spoken.py` |
| `e2e-reachy` | `ubuntu-24.04` | The virtual cable, upstream's webrtc plugin, then `pytest tests-e2e/test_reachy.py` against the headless sim |
| `e2e-nao` | `ubuntu-24.04` | naoqi-sim's 2.8 images from the cache or built, then `pytest tests-e2e/test_nao.py` against the headless naoqi-sim |

- **The jobs run side by side**, none waiting on another.
- **`fail-fast: false`** on the fast tier's matrix, so one platform's failure leaves the others running.
- **`--locked`**: the sync fails when `uv.lock` does not match `pyproject.toml`, so a dependency edit lands with its relock.
- **The sync installs the `dev` group**, as a contributor's `uv sync` does.
- **Caches.** uv's cache, keyed on the locked entries of the sdist-only packages (`aec-audio-processing`, PyGObject, pycairo), the wheels that cost minutes to build, so a sibling bump keeps it. The spoken and robot jobs also keep the Hugging Face cache (the phonon voices, the robot's emotions), keyed on `uv.lock` with a fallback to the last one.
- **The virtual cable.** A PulseAudio null sink is the cable the player plays into; a source remapped over its monitor is the host's mic; a second null sink is the host's speaker, and its monitor the echo device the room records the host's voice from. PortAudio, under `sounddevice`, lists ALSA devices only, so each gets an ALSA name through the ALSA pulse plugin, and the jobs set the tier's `WICA_E2E_*_DEVICE` variables to them. The robot's job also gives the mic and the speaker a description and a `device.string` and makes them the defaults, so the bridge and the sim's daemon find them through GStreamer's listing.
- **The Nao's job.** WICA Interaction's `e2e-naoqi` for one version, 2.8, the example's Nao v6: it sets `PICTIONAGENT_E2E_NAOQI=1`, `NAOQI_E2E_TARGET=sim` and `NAOQI_E2E_REQUIRED_CAPS=sim,audio_inject,camera,face_props`, so a sim that cannot start, or comes up without what the rounds use, fails the job. naoqi-sim's images are built on the runner with `naoqi-sim fetch-and-build-images` and kept in this repository's Actions cache, keyed on what naoqi-sim compares to the image labels: they hold Aldebaran's software, never a registry or an artifact. It frees disk space first (the 2.8 image and its archive take about 13 GB) and needs no cable, the player's voice going into the sim's own microphone.
- **The robot's job.** It sets `PICTIONAGENT_E2E_REACHY=1`, the tier's opt-in, since the runner's simulator is the job's own. On Linux the headless sim renders its camera offscreen through Mesa's EGL. Upstream's pinned action installs the webrtc plugin no Ubuntu archive ships. `REACHY_MINI_E2E_REQUIRED_CAPS=audio,camera,props:face` fails a sim that comes up without its audio, its camera or the portraits the player is.
- **Nothing passes by skipping.** The end-to-end jobs set `WICA_E2E_FAIL_ON_MISSING=1`: a missing key or device fails the job rather than turning it green with nothing tested.
- **Evidence.** A failed end-to-end job uploads the rounds' evidence as an artifact.
- **Timeouts.** Each job carries a `timeout-minutes` well under GitHub's default.
- **Not run in CI:** the live drawing generator test (`tests-e2e/test_drawing_live.py`), which needs a Hugging Face token; the rounds use the fixed drawing.

### Secrets and protection

- **Two secrets**, `WICA_ANTHROPIC_API_KEY` and `DEEPGRAM_API_KEY`, for the end-to-end jobs. The other jobs call no provider. Since the end-to-end jobs never run on a pull request, a fork's lack of secrets never reaches them.
- **The status checks to require on `main`** are `check` and the three `fast-tier` entries. The end-to-end jobs are not required until their history shows them stable: they call live services and are not deterministic. Requiring checks is a repository setting on GitHub, outside the repository.

## Open questions

- **A run with the examples' providers.** The tier runs Claude Haiku 5.5; the example configs name another model. A scheduled run with the examples' providers would catch a provider that stops working, as the Hugging Face router did.
- **Linux arm64 and Intel macOS.** Not tried. Each joins the fast tier's matrix once its dev group is checked to install there.
