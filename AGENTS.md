# Agent instructions

Start at [specs/_index.md](specs/_index.md) for an overview of the specs and their status before making design decisions or writing code — it lists each spec and whether it's still open ("Draft"/"Not started"), design-validated ("Stable"), or built ("Implemented"). For what's been (or is being) built, see [plans/_index.md](plans/_index.md), which lists each implementation plan and its status ("Todo"/"In progress"/"Done").

## Project map

Where things live. This is a coarse, module-level map — for the full file inventory use `git ls-files`; for design detail follow the spec links.

### Top-level layout

| Path | What's there |
|---|---|
| `src/pictionagent/` | The package, in two areas ([specs/project.md](specs/project.md), "Layout"): the capabilities under `capabilities/` (the game), which import nothing of the app, and the app under `app/` (see below), which names no robot type |
| `specs/` | Pre-implementation design docs, one per concept, each with a `**Status:**` — indexed by [specs/_index.md](specs/_index.md) |
| `plans/` | Implementation plans turning settled specs into buildable steps — indexed by [plans/_index.md](plans/_index.md) |
| `tests/` | Fast, deterministic, no-network tests; mirrors the `src/pictionagent/` module structure, subpackages included; `test_layout.py` checks the import rules, `test_project_map.py` this map and the spec frontmatter |
| `tests-e2e/` | Opt-in live tests that call real external services (not collected by default `pytest`) |
| `.github/workflows/` | Continuous integration: the static gate and the fast tier on every pull request, the end-to-end tier on `main` — [specs/ci.md](specs/ci.md) |
| `prompts/` | The default host character (`host.md`), the persona file the configs name, the one part of the prompt meant to be edited; and each robot's part of the persona (`reachy.md`, `naoqi.md`), named by its body's definition, saying how that body hosts the game and celebrates a right guess |
| `config.*.example.json` | The example configs, one per setup (the computer typed or spoken, the Reachy Mini, the Nao): templates to copy to a git-ignored `*.local.json` |

### `src/pictionagent/` modules

<!-- One row per concept module. Keep this in sync with the code (a test enforces it). -->

| Module | Role | Spec |
|---|---|---|
| `src/pictionagent/__init__.py`, `src/pictionagent/*/__init__.py` | Package glue (no concept of its own) | — |
| `src/pictionagent/capabilities/game/capability.py` | `GameCapability`: the game as a WICA Interaction capability, body-agnostic — its entries, Commands, guard, instructions, the producer that seeds the World and derives the phase, the board | [capability.md](specs/capability.md) |
| `src/pictionagent/capabilities/game/world.py` | The game's World entries, declared as WICA Interaction `InputEntry` records, and the `game_phase` derivation | [world.md](specs/world.md) |
| `src/pictionagent/capabilities/game/commands.py` | Every game Command and the round-safety guards | [commands.md](specs/commands.md) |
| `src/pictionagent/capabilities/game/board.py` | The round as the page shows it: segments, category, phase, the reveal once resolved | [page.md](specs/page.md) |
| `src/pictionagent/capabilities/game/drawer.py` | The World-free playback device: points and segments, pace then publish, graceful stop | [drawing.md](specs/drawing.md) |
| `src/pictionagent/capabilities/game/drawing_generator.py` | The World-free concept-to-points generator: generated image, the subject's outline, resampling | [drawing.md](specs/drawing.md) |
| `src/pictionagent/capabilities/game/config.py` | The `game` section, `GameConfig`: the game's settings, each with a default | [configuration.md](specs/configuration.md) |
| `src/pictionagent/capabilities/game/instructions.py` | The game's section of the host's prompt, assembled from the packaged fragments (`instructions/*.md`) by the `Setup`, what else the session holds | [persona.md](specs/persona.md), [game.md](specs/game.md), [capability.md](specs/capability.md) |
| `src/pictionagent/app/main.py` | The `pictionagent --config` command | [app.md](specs/app.md) |
| `src/pictionagent/app/config.py` | The config file's loaders (`from_dict`, `from_json`, `from_json_file`): the `game` section read by the game's `GameConfig`, a WICA Interaction config under `wica_interaction`, the robot's fallback on the computer | [configuration.md](specs/configuration.md) |
| `src/pictionagent/app/controller.py` | The `GameController`: builds WICA Interaction's `Session` from the config (the body and its fallback, the capabilities, the agent with the character and the body's part of the persona), then adds the text voice, the game and the page; starts and closes it; the one object the page talks to | [session.md](specs/session.md), [page.md](specs/page.md) |
| `src/pictionagent/app/text_voice.py` | The text voice: the host's lines read on the page when nothing speaks, and its section (`speaking_text.md`) | [persona.md](specs/persona.md) |
| `src/pictionagent/app/conversation.py` | How the game reads in WICA's transcript, the secret masked | [page.md](specs/page.md) |
| `src/pictionagent/app/page.py` | The Gradio page: pure render functions over the controller's snapshot, and the thin Blocks that mount them and WICA's panels | [page.md](specs/page.md) |
| _(add your modules here as you build them)_ | | |

**Keep this map current:** when you add, rename, or remove a `src/pictionagent/` module (in any subpackage) or a root directory, update the map in the same change — same discipline as keeping spec/plan statuses honest (below). A test (`tests/test_project_map.py`) enforces that every module of `src/pictionagent/`, subpackages included, appears here and vice-versa — and that the spec frontmatter (see below) stays honest too.

## Keeping statuses current

Specs and plans both carry a status, and you are responsible for keeping it honest as work progresses — update it in the same change that does the work, not as an afterthought:

- **Spec status** (`**Status:**` line near the top of each spec, and the Status column in [specs/_index.md](specs/_index.md)) tracks *design maturity* and *whether the code reflects the spec*, as a lifecycle: `Not started` → `Draft` (open questions remain) → `Stable` (design settled, reviewed and validated — open questions are deferrals only — but **not necessarily implemented yet**) → `Implemented` (a `Done` plan has built it and the code matches the spec). Keep the `**Status:**` line and the index row in sync.
  - **`Stable` is the design-review gate, not an implementation claim.** Promote `Draft` → `Stable` once the core design is settled and its remaining open questions are genuine deferrals (not load-bearing unknowns) — this is where the design is validated *before* code is written. No implementation is required to be `Stable`.
  - **`Implemented` means code matches.** Promote `Stable` → `Implemented` only once a plan implementing it is `Done` (lint, type check, tests all pass — see Verification). This is the one transition that asserts design and code are in sync.
  - **When you edit an `Implemented` spec in a way that requires new code, set its status to `Updated` in the same change.** `Updated` means the design is settled but the existing implementation now lags it — a stronger warning than `Stable`, because there is stale code to fix, not just code to write. Then write a new implementation plan for the gap (see below) and, once that plan is `Done`, flip the spec back to `Implemented`. This `Implemented → Updated → Implemented` loop keeps a spec's status an honest signal of whether the code actually matches it — never leave a re-designed spec sitting at `Implemented`.
  - A purely editorial edit to a `Stable` or `Implemented` spec (typos, clarifications, reordering — nothing that changes what the code should do) keeps its status; it does **not** need `Updated`.
- **Plan status** (`**Status:**` line near the top of each plan, and the Status column in [plans/_index.md](plans/_index.md)) tracks *implementation progress*: `Todo` → `In progress` → `Done`. Mark a plan `Done` only once it's implemented and verified (lint, type check, tests all pass — see Verification). Keep the `**Status:**` line and the index row in sync.
- Whenever you add a spec or plan, add its row to the relevant `_index.md`; whenever you change a status, change it in both the file and the index.

## Spec frontmatter

Every spec opens with a YAML frontmatter block naming the code and tests it governs:

```
---
code:
  - src/pictionagent/<module>.py
tests:
  - tests/test_<module>.py
---
```

This is the **spec → code/tests** mapping — the inverse of the module → spec column in the Project map above. Its job is to give the **spec-drift checks** an explicit, version-controlled scope: the exact files to diff a spec against, so a checker never has to guess which code implements a given spec. `code:` names the implementation the spec specifies; `tests:` names the tests that pin its behavior (may be empty/absent).

The mapping is **many-to-many**: a file can be governed by several specs, so the same path legitimately appears in more than one spec's frontmatter.

**Keep it current** (same discipline as statuses): when you move, rename, or delete a file a spec governs — or add a new `src/pictionagent/` module — update the affected spec's `code:`/`tests:` in the same change. `tests/test_project_map.py` enforces these invariants: every spec carries a `**Status:**` line, every path listed by an `Implemented` spec exists (a spec not yet implemented names the files it *will* govern), every spec declares a non-empty `code:` list, and every concept module in `src/pictionagent/` is named by at least one spec (`__init__.py` is exempt as package glue).

## Testing

- Write functional tests: exercise what a feature/function actually does (inputs → outputs, state changes, side effects), not just that it runs or matches its signature.
- Avoid trivial/tautological tests — e.g. asserting a constant, asserting an object is not `None`, asserting a mock was called. If a test would pass for a broken implementation, it's not worth writing.
- Prefer driving the public API the way a real caller would over asserting on internals.

### Live/e2e tests

Some tests call real external services over the network. They live in `tests-e2e/`, a directory separate from `tests/`, so the default `uv run pytest` never runs them — no network access or credentials are needed for the normal dev loop. Run them explicitly, and only when you actually want to verify against a live service. Tests that lack their required credentials should **skip**, not fail, so the tier is safe to run with only the keys you happen to have.

The tier plays real rounds on four setups (specs/e2e.md):

```
uv run pytest tests-e2e/test_computer_typed.py                         # WICA_ANTHROPIC_API_KEY
WICA_E2E_MIC_DEVICE="BlackHole 2ch" uv run pytest tests-e2e/test_computer_spoken.py   # + DEEPGRAM_API_KEY, a virtual audio cable
PICTIONAGENT_E2E_REACHY=1 REACHY_MINI_E2E_SIM_VIEWER=1 WICA_E2E_MIC_DEVICE="BlackHole 2ch" uv run pytest tests-e2e/test_reachy.py   # + the MuJoCo simulator
PICTIONAGENT_E2E_NAOQI=1 NAOQI_E2E_SIM_VERSION=2.8 uv run pytest tests-e2e/test_nao.py   # + Docker and naoqi-sim's images; no cable
uv run pytest tests-e2e/test_drawing_live.py                           # PICTIONAGENT_HF_TOKEN
```

The computer and robot setups play the host's voice on the default output unless `WICA_E2E_SPEAKER_DEVICE` names another device. The player's voice goes to `WICA_E2E_PERSON_VOICE_DEVICE` (default: the mic device, so unheard); to hear it, name a macOS Multi-Output Device holding the cable and your speakers. On macOS the robot's rounds need the simulator's viewer (`REACHY_MINI_E2E_SIM_VIEWER=1`, an unlocked GUI session): a headless sim renders no camera there, and the rounds skip saying so. `WICA_E2E_FAIL_ON_MISSING=1` turns every skip into a failure.

## Implementation plans

- Write implementation plans as files in the [plans](plans/) folder.
- Name each file `YYYYMMDDHHmm_plan-title.md`: a compact date-time prefix, then an underscore, then a kebab-case title (words separated by `-`).
  - Example: `202607201830_world-registry-refactor.md`
- Give each plan a `**Status:**` line just under its title (`Todo`/`In progress`/`Done`) and add a row for it to [plans/_index.md](plans/_index.md). Keep both current as work progresses (see "Keeping statuses current" above).
- Start from [plans/_plan-template.md](plans/_plan-template.md).

## Verification

After any code change, run linting, type checking, and tests, and fix any failures before considering the work done. CI runs the same gate on every pull request ([specs/ci.md](specs/ci.md)).

## Commands

```
uv sync --dev
uv run ruff check .
uv run ruff format .
uv run pyright
uv run pytest
uv run pictionagent --config config.computer.local.json   # play
```
