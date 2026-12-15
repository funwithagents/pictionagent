---
code:
  - src/pictionagent/capabilities/game/instructions.py
  - prompts/host.md
  - src/pictionagent/capabilities/game/instructions/game_rules.md
  - src/pictionagent/capabilities/game/instructions/speaking_aloud.md
  - src/pictionagent/capabilities/game/instructions/hearing_speech.md
  - src/pictionagent/capabilities/game/instructions/hearing_typed.md
  - src/pictionagent/capabilities/game/instructions/reachy.md
  - src/pictionagent/capabilities/celebrate/celebrate.md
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

Pictionagent writes four of those parts: the host's character, which the user can edit; the game's own section, assembled in `capabilities/game/instructions.py` from Markdown fragments packaged with it; `celebrate`'s section on the robot ([celebrate.md](celebrate.md)); and the text voice's, the app's. Out of scope: the content of the game rules, which [game.md](game.md) owns.

## Decided

### The prompt, in order

| # | Part | From | Included |
|---|---|---|---|
| 1 | The host's character | The file `wica_interaction.persona_file` names, relative to the config file | Always |
| 2 | The body's capabilities' sections | WICA Interaction: `speech`'s "How you speak", on the robot `robot_control`'s "How you move" with its emotion names, `people`'s "The people around you", `tracking`'s "Following a person" | Each when that capability is there |
| 3 | `hearing`'s section | WICA Interaction: "Dictation" | With `hearing` |
| 3b | `celebrate`'s section | `celebrate.md`: the robot's emotions in the game ([celebrate.md](celebrate.md)) | On the robot, with `robot_control` |
| 4 | The text voice's section | `speaking_text.md` ("The text voice", below) | Without a spoken voice |
| 5 | **The game's section** | `persona.py`, below | Always |
| 6 | The page's section | WICA Interaction: "Typed text" | Always |

The session adds the capabilities in this order, and WICA places their sections in the order added ([session.md](session.md), "Build").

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
| `reachy.md` | `setup.robot` | The robot's body rules in the game (below) |

Every fragment is written in the second person and stands on its own under its own heading, so any combination reads as one prompt.

- **`speaking_aloud.md`, "Let yourself finish".** Saying something new cuts off what is still being spoken, and a Command completing gives the host a turn while it speaks. So while its `say` is running it says nothing new and starts nothing that can wait, it leaves a next note to be called back when its speech ends, and it cuts itself off only on purpose (a right guess, a player asking to stop). **No fragment names the syntax** (the `<say>` tag, the `<next>` tag): WICA's runtime primer teaches how the host speaks and leaves a note, and with the output Command bound as a tool it teaches a tool call instead, so a fragment that named the tag would contradict it. The fragments say only what the game's pace needs. The written voice has no such rule: its lines are delivered at once.
- **`hearing_speech.md`.** Speech recognition mishears: a guess that sounds like the answer may well be the answer, and an utterance that makes no sense can be ignored or asked again. Several people may be talking.
- **`hearing_typed.md`.** A typed line arrives as written: allow for typos when judging a guess. Typing always works, so it is always there.
- **`reachy.md`.** The game on a Reachy Mini: what the body is (a small desktop robot, hosting from the table); acting only through its Commands and knowing only what their results say. The rules of the robot's emotions in the game (celebrating a right guess first, `play_emotion` kept for a few other moments, never speaking while an emotion plays, a right guess in two turns) are no longer here: they are `celebrate`'s section, which comes and goes with it ([celebrate.md](celebrate.md), "Its section"). Between `<!-- if perceives -->` and `<!-- end -->`, following the player the host talks with, without letting it interrupt a round. The assembly keeps a marked paragraph, without its markers, or drops it. The emotion names, how the emotions and the motors work and what the host is told about the people are the robot's own sections (part 2), which this fragment refers to.

### The text voice

On the computer without a voice, the host's `<say>` tag is a text-only `say` that plays nothing: its lines are read on the page. The app adds this voice itself, as a small capability of its own, `text_voice` (`app/text_voice.py`), with WICA Interaction's `TextVoice.say` as its output and `speaking_text.md`, packaged with it, as its section: the players read the host on their screen, so it writes to be read. The page's own fallback voice is not used, because its section says the person talks out loud, which is wrong when the players type.

### The host's character

`prompts/host.md`, at the repository root, is the default character: a warm, brief, playful game host who is never mean about a wrong guess and stays in character. It says nothing about the rules, the Commands, or how it speaks.

The example configs name it ([app.md](app.md)). It is the one part of the prompt meant to be edited: changing it, or pointing a config at another file, changes who the host is without touching the game. The game's fragments ship inside the package because they must match the code.

`clear_drawing` is the one game Command the rules do not teach: it is a picture-only reset outside the round's flow. A test checks that every other Command, and only names that exist in the code, appear in the rules.

### Invariants

- The game's section never names a Command or a World entry the session does not have: it never names `celebrate` or `play_emotion`, and the robot's paragraphs appear only on the robot. `celebrate`'s section, which names `play_emotion`, comes only with `robot_control` ([celebrate.md](celebrate.md), "It requires `robot_control`").
- No part mentions a setup the session is not in: "if you have a robot body…" never appears.
- The assembled text contains no unfilled placeholder.

## Testing

`tests/capabilities/game/test_instructions.py`: for each setup, which fragments the game's section holds; no setup naming `celebrate` or `play_emotion`; the marked paragraph kept or dropped, their markers never left; every game Command but `clear_drawing` taught, and no name the code lacks; no unfilled placeholder. `tests/app/test_text_voice.py`: the text voice's section. `tests/app/test_controller.py` checks the composed prompt of a session: the character first, then the sections in the order above.

## Open questions

- **The robot's body description.** "You are a Reachy Mini…" belongs to the body, not to the game. WICA Interaction keeps it in its own persona file for now, and plans a section of the body's own; then `reachy.md` keeps only the game's rules.
- **Language.** The fragments are in English; the host can still speak another language if its character says so. Translated fragments are not planned.
- **A character per body.** One character serves every setup. A robot-specific character is a matter of pointing the config at another file, not a feature.
