# Overview — Pictionagent

*A global map of the project: what it is, how the pieces fit, and where to read next. This is an orientation document, not a governing spec — it declares no `code:`/`tests:` and the drift-guard tests skip it (the leading `_`). The authoritative design lives in the per-concept specs it links.*

## What this is

A **draw-and-guess game hosted by an AI agent**. The players pick a category; the agent secretly picks an item in it, draws it stroke by stroke, judges the guesses, and runs the rounds from start to finish.

It is one app, `pictionagent`, built on the **WICA** agentic framework. What the host can do in a given run — speak aloud, hear the players, move a robot's head — is not chosen by a command or a build: it follows from **which sections the config has**. The host always has a body: the computer the game runs on, or a Reachy Mini. With the minimum config it is the computer with no voice: the game is played by typing, the host's lines read on the page. Add a section and the matching capability turns on; the game itself does not change.

## The core idea: one game, capabilities from the config

| Config section | Required | What it turns on |
|---|---|---|
| `wica` | yes | The agent (provider, model, the host's character file) |
| `game` | yes | The game's own settings (categories, pacing, drawing generation) |
| `asr` | no | Spoken guesses; typing still works |
| `tts` | no | A spoken voice through the computer's speakers |
| `audio_processing` | no | Echo cancellation and noise suppression on the computer's mic |
| `reachy` | no | A Reachy Mini as the body instead of the computer: its voice, mic, emotions, the players it sees |

Absent means off. Three things are derived from the sections, at session start, and nothing else reads them:

- the **session** ([session.md](session.md)): which body is entered, where the host's words go, whether speech is listened to;
- the **persona** ([persona.md](persona.md)): the host's character plus one packaged fragment per capability;
- the **page** ([page.md](page.md)): panels for modules that are off are not drawn.

The game logic — the World entries, the Commands, the drawing — is identical in every configuration. The record the three read is specified in [capabilities.md](capabilities.md).

## What comes from WICA Interaction

Pictionagent depends on **WICA Interaction** for the hardware-facing parts and writes its own app around them:

| Reused from WICA Interaction | For |
|---|---|
| The `Embodiment` protocol | The one shape the session build is written against |
| `ComputerEmbodiment` | The computer as the body: the spoken voice through the speakers, or a text-only `say` without `tts`; the mic processing |
| `ReachyEmbodiment` | The robot's voice and mic, its action Commands, the players it sees as an input |
| `AsrBridge` | Speech in: live partial text, each closed utterance delivered once |
| Its config classes and small config helpers | Filling the objects the two embodiments take |

**Not** reused: its session build and lifecycle, its page, its config loaders, its personas, hand signs, dictation, the latency view. Everything else comes from the sibling libraries directly: WICA (the agent), `asr-engine`, `tts-engine`, and `reachy-mini-bridge`.

## End-to-end data flow

```
 typed box ─────────────────────────────┐
 mic ─▶ AsrBridge ─ final utterance ────┴─▶ world "player_utterance" ─▶ WICA Agent
          └─ partial text ─▶ page (inert)                                │
                                                                         ├─ <say>…</say> ─▶ the body's voice, spoken or text-only ─▶ heard / read
 body.inputs() (the robot's users) ─▶ world ───────────────────────────▶ │
                                                                         ├─ game Commands ─▶ world (round state) ─▶ game_phase (derived)
                                                                         │        └─ start_drawing ─▶ Drawer ─ segment events ─▶ board ─▶ page canvas
                                                                         └─ body.commands() (the robot's emotions, motors, gaze)
```

Only two things wake the agent: a player utterance, and the completion of one of its own Commands (the drawing finishing, the grace clock expiring). The phase of the round is never set by the agent: it is derived from the state its Commands write ([world.md](world.md)).

## The modules

One flat package, `src/pictionagent/`, one module per concept:

| Module | Role | Spec |
|---|---|---|
| `world.py` | The game's World entries, the `player_utterance` input, the `game_phase` derivation | [world.md](world.md) |
| `commands.py` | Every game Command, with its World effect and the round-safety guards | [commands.md](commands.md) |
| `drawer.py`, `drawing_generator.py` | The World-free drawing engine: points, playback, graceful stop; concept → points | [drawing.md](drawing.md) |
| `config.py` | The config file's loader; the `game` section | [configuration.md](configuration.md) |
| `capabilities.py` | What this session can do | [capabilities.md](capabilities.md) |
| `persona.py`, `persona/*.md` | The persona assembled from the host's character and the packaged fragments | [persona.md](persona.md), [game.md](game.md) |
| `controller.py` | The `GameController`: builds, starts and closes one session, and is the one object the page talks to | [session.md](session.md) |
| `mic.py` | The microphone the players can mute: silence to the recogniser while muted | [session.md](session.md) |
| `board.py`, `conversation.py`, `page.py` | The round as the page shows it; how the game reads in the conversation, the secret redacted; the render functions and the Gradio page | [page.md](page.md) |
| `app.py` | The `pictionagent --config` command and its lifecycle | [app.md](app.md) |

Plus the cross-cutting [project.md](project.md) (tooling, dependencies, extras) and [testing.md](testing.md).

## What it is (and isn't) — v1

- **The computer or the robot, from one config.** The computer, with or without a voice, or a Reachy Mini; speech in or typing.
- **The canvas is the only drawing surface.** The drawing engine is written so a physical arm can draw the same segments later; none is built.
- **No scoring, no player identities.** A round is guessed, revealed or cancelled; who guessed is not tracked.
- **A guess said while the host is reasoning is lost.** WICA runs one reasoning call at a time and drops inputs arriving mid-step; there is no barge-in. Accepted for v1.
- **No hand signs, no dictation, no latency view.**
- **Nothing persists.** The World starts empty each session.

## Where to start reading

- The game as the players live it, and the rules the host is taught: [game.md](game.md)
- The state and the actions: [world.md](world.md), [commands.md](commands.md), [drawing.md](drawing.md)
- How a config becomes a running session: [configuration.md](configuration.md), [capabilities.md](capabilities.md), [persona.md](persona.md), [session.md](session.md)
- What is on screen: [page.md](page.md); how the app is launched: [app.md](app.md)
- Status of every spec: [_index.md](_index.md); build status: [../plans/_index.md](../plans/_index.md)
