# Pictionagent

Pictionagent is a draw-and-guess game hosted by an AI agent: the players pick a category, the agent secretly picks an item in it and draws it stroke by stroke, and it judges the guesses, celebrates or nudges, and runs the rounds from start to finish. It is an application of the **WICA** agentic framework, built on **WICA Interaction** for the spoken conversation and for the body the agent plays through. The design revolves around keeping the game generic over its **embodiment**: the game logic, the World it reasons over and its Commands are written once, and the same game runs on the computer it is launched on or in a robot, with what a given body adds (its voice, its expressions, how the drawing is physically produced) kept behind the embodiment boundary.

> **New here?** Read [_overview.md](_overview.md) first: what the app is, how a config becomes a running game, what comes from WICA Interaction, and how the specs below fit together.

## Specs

<!-- One row per concept spec. Keep the Status column in sync with each spec's `**Status:**` line. -->

| Spec | Description | Status |
|---|---|---|
| [project.md](project.md) | Project structure and tooling: Python version, packaging with uv, layout conventions, runtime dependencies and extras, the one entry point | Implemented |
| [testing.md](testing.md) | Testing strategy: two-tier `tests/`/`tests-e2e/` split, functional-test philosophy, shared fakes and whole rounds over a fake model in the fast tier, skip-without-credentials live tier | Implemented |
| [game.md](game.md) | The game: one round, the fixed categories, the phases, timing and grace, resolution, the secret; owns the game-rules fragment of the persona | Implemented |
| [world.md](world.md) | The game's World entries and which the model sees, as WICA Interaction `InputEntry` records; what the players say reaching the host through `hearing`'s `speech_input` and the page's `typed_input`; the `game_phase` derivation and its listener | Implemented |
| [capability.md](capability.md) | The game as a WICA Interaction capability: `GameCapability`, its entries, Commands, guard, instructions and producer, the board it holds, the setup it is taught by, in a package of its own that imports nothing of the app | Implemented |
| [celebrate.md](celebrate.md) | `celebrate`, a capability bound to the robot: a happy emotion picked from a list on a right guess, played through the robot's bridge, requiring `robot_control`; its section, the robot's emotions in the game | Implemented |
| [commands.md](commands.md) | The catalog of game Commands with their World effects, the round-safety guards, how they are built over the World, the Drawer and the generator | Implemented |
| [drawing.md](drawing.md) | The World-free drawing engine: points and segments, the concept-to-points generator, the `Drawer`'s pace-then-publish playback, graceful stop | Implemented |
| [configuration.md](configuration.md) | The one config: the `game` section and a WICA Interaction config, whole, under `wica_interaction`; the family's three loaders; the robot's fallback on the computer; secrets by environment variable | Implemented |
| [persona.md](persona.md) | The host's prompt: the editable character, each capability's section, and the game's own section assembled from packaged fragments by what the session holds; the text voice | Implemented |
| [session.md](session.md) | One session per process: a Gradio-free `GameController` building WICA Interaction's `Session` from the config, the game one of its capabilities; build, start, close, its synchronous verbs and single snapshot, the robot's fallback, muting the microphone, degraded sessions | Implemented |
| [page.md](page.md) | What is on screen: the page in three layers (controller snapshot, pure render functions, thin Blocks), a Game tab with the drawing as large as the window, the countdown over it and subtitles under it, and a Control tab, the board, WICA's transcript with the game's display hook, the redaction of the secret, the module and debug panels, the mute button | Implemented |
| [app.md](app.md) | The app as launched: the `pictionagent --config` command, its load → build → page → start → serve → close lifecycle, degraded start, the example configs | Implemented |
| [e2e.md](e2e.md) | The end-to-end tier: real rounds (guessed, revealed, cancelled) on the three setups (text, computer through a virtual audio cable, Reachy in the simulator), a scripted player who knows the secret, a fixed drawing in rounds and the real generator once | Implemented |
| [ci.md](ci.md) | Continuous integration on GitHub's hosted runners: the static gate and the fast tier on Linux, macOS and Windows on every pull request and push to `main`; the end-to-end tier's three setups on Linux, on `main` and by hand | Stable |
| _(add concept specs here — see [_spec-template.md](_spec-template.md))_ | | |

Each spec also opens with a YAML **frontmatter** block declaring the `code:` and `tests:` files it governs — the spec → code/tests mapping the spec-drift checks use to scope what they compare. Keep it current when files move, and see [AGENTS.md](../AGENTS.md) ("Spec frontmatter") for the full convention.

### Status legend

- **Not started** — no design decisions made yet
- **Draft** — actively being brainstormed/defined, contains open questions
- **Stable** — design settled, reviewed and validated (open questions are deferrals only), **ready to implement but not necessarily implemented yet**. This is the design-review gate, before code is written.
- **Implemented** — a **Stable** spec that a `Done` plan has built: the code now exists and matches the spec (design and code in sync)
- **Updated** — an **Implemented** spec since edited in a way that needs new code, so the code no longer matches it; a new implementation plan is needed (or in progress) to catch up. Returns to **Implemented** once that plan is `Done`.
