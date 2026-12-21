# Overview — Pictionagent

*A global map of the project: what it is, how the pieces fit, and where to read next. This is an orientation document, not a governing spec — it declares no `code:`/`tests:` and the drift-guard tests skip it (the leading `_`). The authoritative design lives in the per-concept specs it links.*

## What this is

A **draw-and-guess game hosted by an AI agent**. The players pick a category; the agent secretly picks an item in it, draws it stroke by stroke, judges the guesses, and runs the rounds from start to finish.

It is one app, `pictionagent`, built on the **WICA** agentic framework and on **WICA Interaction**'s library of bodies and capabilities. What the host can do in a given run — speak aloud, hear the players, move a robot's head — is not chosen by a command or a build: it follows from **what the config activates**. The host always has a body: the computer the game runs on, or a robot WICA Interaction drives (a Reachy Mini, a Nao). The app names no body type: what it says of one body is in that body's part of the persona, which the config names. With the minimum config it is the computer with no voice: the game is played by typing, the host's lines read on the page. Activate a capability and the host gains it; the game itself does not change.

## The core idea: the game is one capability among others

WICA Interaction's **session** puts a body and its **capabilities** around a WICA agent. A capability is a package of what the agent needs for one thing: World entries, Commands, the instructions that teach them, a producer that feeds them. The game is one ([capability.md](capability.md)); the others are WICA Interaction's:

| Capability | Comes from | What the host gains |
|---|---|---|
| `speech` | The body | A spoken voice: the computer's speakers, or the robot's |
| `robot_control`, `people`, `tracking` | A robot | Its expressions and motors; the players it sees; following one with its head |
| `hearing` | A definition of the config | Spoken guesses |
| The page | Always | Typed guesses |
| The text voice | Pictionagent, without a spoken voice | Its lines read on the page |
| **The game** | Pictionagent, always | The round, the drawing, the rules |

The config file holds the game's own section and a WICA Interaction config, whole ([configuration.md](configuration.md)). What the session holds decides the rest, and nothing else does:

- the **prompt** ([persona.md](persona.md)): the host's character, then the body's part (how this body hosts the game, and celebrates a right guess, [celebrate.md](celebrate.md)), then each capability's section, the game's own taught by what else is there;
- the **page** ([page.md](page.md)): panels for capabilities that are not there are not drawn.

The game logic — the World entries, the Commands, the drawing — is identical in every configuration.

## What comes from WICA Interaction

| Reused from WICA Interaction | For |
|---|---|
| `Session` | The assembly: the loop, the body entered, the agent, each capability wired as it is added, start and close |
| The embodiments (`ComputerEmbodiment`, `ReachyEmbodiment`…) | The bodies, and the capabilities they provide; the body's part of the persona |
| `HearingCapability` | Speech in: the recogniser over the body's mic, `speech_input`, the mute |
| `PageCapability`, `TextVoice` | Typed text as `typed_input`; the text-only `say` of the text voice |
| `Capability`, `InputEntry` | What the game is built as |
| `WicaInteractionConfig` | The `wica_interaction` section, loaded and checked by its owner |

**Not** reused: its page, its persona files, the latency view. Everything else comes from WICA directly.

## End-to-end data flow

```
 typed box ─▶ page ─ typed_input ───────────────┐
 mic ─▶ hearing (MutableMic ─▶ ASR) ─ speech_input ┴─▶ WICA Agent
          └─ partial text ─▶ page (inert)                │
                                                         ├─ <say>…</say> ─▶ speech, or the text voice ─▶ heard / read
 the robot's people ─▶ world ───────────────────────────▶ │
                                                         ├─ game Commands ─▶ world (round state) ─▶ game_phase (derived)
                                                         │        └─ draw_item ────▶ Drawer ─ segment events ─▶ board ─▶ page canvas
                                                         └─ the robot's Commands (emotions, motors, gaze): the celebration, as its persona part teaches
```

Two things wake the agent in a round: what a player says or types, and the completion of one of its own Commands (the drawing finishing, the grace clock expiring). The phase of the round is never set by the agent: it is derived from the state its Commands write ([world.md](world.md)).

## The modules

`src/pictionagent/`, in two areas: the capabilities, which import nothing of the app, and the app that assembles them ([project.md](project.md), "Layout").

| Module | Role | Spec |
|---|---|---|
| `capabilities/game/world.py` | The game's World entries, the `game_phase` derivation | [world.md](world.md) |
| `capabilities/game/commands.py` | Every game Command, with its World effect and the round-safety guards | [commands.md](commands.md) |
| `capabilities/game/drawer.py`, `drawing_generator.py` | The World-free drawing engine: points, playback, graceful stop; concept → points | [drawing.md](drawing.md) |
| `capabilities/game/board.py` | The round as the page shows it | [page.md](page.md) |
| `capabilities/game/capability.py` | `GameCapability`: the game as a WICA Interaction capability, and its producer | [capability.md](capability.md) |
| `capabilities/game/instructions.py`, `instructions/*.md` | The game's section of the prompt, from packaged fragments | [persona.md](persona.md), [game.md](game.md) |
| `capabilities/game/config.py` | The `game` section | [configuration.md](configuration.md) |
| `app/config.py` | The config file's loaders; the robot's fallback | [configuration.md](configuration.md) |
| `app/controller.py` | The `GameController`: builds, starts and closes one session, and is the one object the page talks to | [session.md](session.md) |
| `app/text_voice.py`, `speaking_text.md` | The text voice and its section | [persona.md](persona.md) |
| `app/conversation.py`, `app/page.py` | How the game reads in the conversation, the secret redacted; the render functions and the Gradio page | [page.md](page.md) |
| `app/main.py` | The `pictionagent --config` command and its lifecycle | [app.md](app.md) |

Plus the cross-cutting [project.md](project.md) (tooling, dependencies, extras) and [testing.md](testing.md).

## What it is (and isn't) — v1

- **The computer or a robot, from one config.** The computer, with or without a voice, or a robot (a Reachy Mini, a Nao); speech in or typing. A right guess is celebrated with the body's own expressions, as its part of the persona teaches ([celebrate.md](celebrate.md)).
- **The canvas is the only drawing surface.** The drawing engine is written so a physical arm can draw the same segments later; none is built.
- **No scoring, no player identities.** A round is guessed, revealed or cancelled; who guessed is not tracked.
- **A guess said while the host is reasoning waits.** WICA runs one reasoning call at a time; what arrives mid-step is kept and answered in one follow-up step once that step ends. There is no barge-in.
- **No hand signs, no latency view.** `hearing` brings WICA Interaction's dictation Commands, unused by the game.
- **Nothing persists.** The World starts empty each session.

## Where to start reading

- The game as the players live it, and the rules the host is taught: [game.md](game.md)
- The state and the actions: [world.md](world.md), [commands.md](commands.md), [drawing.md](drawing.md)
- How a config becomes a running session: [configuration.md](configuration.md), [capability.md](capability.md), [persona.md](persona.md), [session.md](session.md)
- What is on screen: [page.md](page.md); how the app is launched: [app.md](app.md)
- Status of every spec: [_index.md](_index.md); build status: [../plans/_index.md](../plans/_index.md)
