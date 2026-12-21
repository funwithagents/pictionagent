---
code:
  - src/pictionagent/capabilities/game/instructions.py
  - prompts/host.md
  - src/pictionagent/capabilities/game/instructions/game_rules.md
  - src/pictionagent/capabilities/game/instructions/speaking_aloud.md
  - src/pictionagent/capabilities/game/instructions/hearing_speech.md
  - src/pictionagent/capabilities/game/instructions/hearing_typed.md
  - src/pictionagent/capabilities/game/instructions/players_in_view.md
  - prompts/reachy.md
  - prompts/naoqi.md
  - src/pictionagent/app/text_voice.py
  - src/pictionagent/app/speaking_text.md
tests:
  - tests/capabilities/game/test_instructions.py
  - tests/app/test_text_voice.py
---

# Persona

**Status:** Implemented

## Purpose

The host's system prompt, and what of it is the game's. WICA Interaction composes the prompt from parts: the **persona**, who the agent is, set from the file the config names; then one **section per capability**, each teaching what that capability gives ([capability.md](capability.md)); then WICA's own runtime primer. So the host is never told of a voice, ears or a body the session lacks: a capability that is not there adds no section.

Pictionagent writes four of those parts: the host's character, which the user can edit; on a robot, the body's part of the persona, which teaches the game on that body, the celebration of a right guess among it ([celebrate.md](celebrate.md)); the game's own section, assembled in `capabilities/game/instructions.py` from Markdown fragments packaged with it; and the text voice's, the app's. Nothing of it names a body type in code: what is said of a body is in the body's part, which the config chooses. Out of scope: the content of the game rules, which [game.md](game.md) owns.

## Decided

### The prompt, in order

| # | Part | From | Included |
|---|---|---|---|
| 1 | The host's character | The file `wica_interaction.persona_file` names, relative to the config file | Always |
| 1b | The body's part | The file the activated body's definition names, its `persona_file` ("The body's part", below) | When the body's definition names one |
| 2 | The body's capabilities' sections | WICA Interaction: `speech`'s "How you speak", on a robot `robot_control`'s "How you move" with what it can play, `people`'s "The people around you", `tracking`'s "Following a person" | Each when that capability is there |
| 3 | `hearing`'s section | WICA Interaction: "Dictation" | With `hearing` |
| 4 | The text voice's section | `speaking_text.md` ("The text voice", below) | Without a spoken voice |
| 5 | **The game's section** | `persona.py`, below | Always |
| 6 | The page's section | WICA Interaction: "Typed text" | Always |

WICA Interaction joins 1 and 1b into the persona; the session adds the capabilities in the order of the rest, and WICA places their sections in the order added ([session.md](session.md), "Build").

### The body's part

WICA Interaction's persona is the character every body shares, then the activated body's own part (its `specs/embodiment-switch.md`, "The persona"). Pictionagent uses the second for what the game needs to say of one body, so the code never asks which body it runs on:

- **`prompts/reachy.md`**, named by the Reachy Mini's definition in `config.reachy.example.json` and in the live tier's robot config: you are a Reachy Mini hosting from the table; you act only through your Commands and know only what their results say; the celebration of a right guess with `play_emotion` and a few short happy emotions, the emotions kept for a few other moments, never speaking while one plays, a right guess in two turns ([celebrate.md](celebrate.md)).
- **`prompts/naoqi.md`**, named by the NAOqi robot's definition in `config.nao.example.json` and in the live tier's Nao config: you are a humanoid robot, which one being said by `robot_control`'s "Your body" (the robot reports whether it is a Nao or a Pepper); the motors start off, so `wake_up` when a player first asks to play, and no `rest` in a round; the celebration with `play_reaction` and four happy reaction types; one body acting in order, a right guess in two turns ([celebrate.md](celebrate.md)).
- **The computer has none**: its character is enough, and a right guess is answered in one go.
- A new body gets a file of its own, named by its definition; nothing else changes.

A body part is the app's, written for the game: it may name the game's Commands (`end_round`, `stop_drawing`) and the body's (`play_emotion`). It is written for the body as its example config activates it ([celebrate.md](celebrate.md), "What it costs"). Like the fragments, it never names the syntax of speech or of a next note.

On the robot's fallback on the computer ([configuration.md](configuration.md), "The fallback") the body's definition is replaced, so its part goes with it: the computer is never told it is a robot.

### The game's section

```python
def game_instructions(setup: Setup, *, grace_seconds: int) -> str  # capabilities/game/instructions.py
def text_voice_instructions() -> str  # app/text_voice.py
```

A pure function: the setup in, the section out, the fragments read from the package. Its parts, in order:

| Fragment | Included | Teaches |
|---|---|---|
| `game_rules.md` | Always, `{grace_seconds}` filled in | The game ([game.md](game.md)) |
| `speaking_aloud.md` | `setup.spoken` | Letting yourself finish (below) |
| `hearing_speech.md` | `setup.hears_speech` | Judging guesses speech recognition heard |
| `hearing_typed.md` | Always | Judging typed guesses |
| `players_in_view.md` | `setup.perceives` | The players the body sees, in the game (below) |

Every fragment is written in the second person and stands on its own under its own heading, so any combination reads as one prompt.

- **`speaking_aloud.md`, "Let yourself finish".** Saying something new cuts off what is still being spoken, and a Command completing gives the host a turn while it speaks. So while its `say` is running it says nothing new and starts nothing that can wait, it leaves a next note to be called back when its speech ends, and it cuts itself off only on purpose (a right guess, a player asking to stop). **No fragment names the syntax** (the `<say>` tag, the `<next>` tag): WICA's runtime primer teaches how the host speaks and leaves a note, and with the output Command bound as a tool it teaches a tool call instead, so a fragment that named the tag would contradict it. The fragments say only what the game's pace needs. The written voice has no such rule: its lines are delivered at once.
- **`hearing_speech.md`.** Speech recognition mishears: a guess that sounds like the answer may well be the answer, and an utterance that makes no sense can be ignored or asked again. Several people may be talking.
- **`hearing_typed.md`.** A typed line arrives as written: allow for typos when judging a guess. Typing always works, so it is always there.
- **`players_in_view.md`, "The players in front of you".** With a body that sees people (its `people`, whatever the body): "The people around you" says what the host is told of the people its camera sees, and none of them is a cue to open a round. Between `<!-- if follows -->` and `<!-- end -->`, with `tracking` as well: "Following a person" says how to follow one with the head, and during the game the host follows the player it talks with, never letting it interrupt a round. The assembly keeps a marked paragraph, without its markers, or drops it. What the body is, and how it celebrates, are not here: they are the body's part ("The body's part").

### The text voice

On the computer without a voice, the host's `<say>` tag is a text-only `say` that plays nothing: its lines are read on the page. The app adds this voice itself, as a small capability of its own, `text_voice` (`app/text_voice.py`), with WICA Interaction's `TextVoice.say` as its output and `speaking_text.md`, packaged with it, as its section: the players read the host on their screen, so it writes to be read. The page's own fallback voice is not used, because its section says the person talks out loud, which is wrong when the players type.

### The host's character

`prompts/host.md`, at the repository root, is the default character: a warm, brief, playful game host who is never mean about a wrong guess and stays in character. It says nothing about the rules, the Commands, or how it speaks.

The example configs name it ([app.md](app.md)). It is the one part of the prompt meant to be edited: changing it, or pointing a config at another file, changes who the host is without touching the game. The game's fragments ship inside the package because they must match the code.

`clear_drawing` is the one game Command the rules do not teach: it is a picture-only reset outside the round's flow. A test checks that every other Command, and only names that exist in the code, appear in the rules.

### Invariants

- The game's section never names a Command or a World entry the session does not have, and never a body: no body's Command (`play_emotion`, `play_reaction`), and no body type. What it says of a body follows what the session holds (`people`, `tracking`).
- No part of the game's mentions a setup the session is not in: "if you have a robot body…" never appears. What is true of one body only is in that body's part, which comes with that body only.
- The assembled text contains no unfilled placeholder.

## Testing

`tests/capabilities/game/test_instructions.py`: for each setup, which fragments the game's section holds; no setup naming a body's Command or a body type; the marked paragraph kept or dropped, their markers never left; every game Command but `clear_drawing` taught, and no name the code lacks; no unfilled placeholder. `tests/app/test_text_voice.py`: the text voice's section. `tests/app/test_controller.py` checks the composed prompt of a session: the character first, then the body's part when its definition names one, then the sections in the order above.

## Open questions

- **Language.** The fragments are in English; the host can still speak another language if its character says so. Translated fragments are not planned.
- **A character per body.** One character serves every setup; what differs by body is the body's part. A robot-specific character is a matter of pointing the config at another file, not a feature.
