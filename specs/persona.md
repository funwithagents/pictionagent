---
code:
  - src/pictionagent/persona.py
  - prompts/host.md
  - src/pictionagent/persona/speaking_aloud.md
  - src/pictionagent/persona/speaking_text.md
  - src/pictionagent/persona/hearing_speech.md
  - src/pictionagent/persona/hearing_typed.md
  - src/pictionagent/persona/reachy.md
tests:
  - tests/test_persona.py
---

# Persona

**Status:** Implemented

## Purpose

The host's system prompt, assembled for each session from parts: the host's character, which the user can edit; the game rules; and one packaged fragment per capability the session has. Implemented in `persona.py`, with the fragments as Markdown files in the package.

Assembling it, instead of shipping one prompt per setup, is what keeps the prompt truthful: the host is never told it has a voice, ears or a body that this session lacks. Out of scope: the content of the game rules, which [game.md](game.md) owns.

## Decided

### The parts, in order

| # | Part | Source | Included |
|---|---|---|---|
| 1 | The host's character | The file the `wica` section names as `agent.system_prompt_file`, relative to the config file | Always |
| 2 | The game rules | `persona/game_rules.md`, with `{grace_seconds}` filled in | Always |
| 3 | How you speak | `speaking_aloud.md` if `speaks_aloud`, else `speaking_text.md` | Always, one of the two |
| 4 | How you hear | `hearing_speech.md` if `hears_speech`, else `hearing_typed.md` | Always, one of the two |
| 5 | Your body | `reachy.md` | When `body` is `reachy` |
| 6 | The body's own addendum | The entered robot's `prompt_addendum` | On the robot, when it is not empty |

```python
def assemble_persona(
    character: str,
    capabilities: Capabilities,
    *,
    grace_seconds: int,
    body_addendum: str = "",
) -> str
```

It is a pure function: text in, text out, the fragments read from the package. The session resolves the character file and passes the result to WICA as an inline system prompt ([session.md](session.md)).

### The host's character

`prompts/host.md`, at the repository root, is the default character: a warm, brief, playful game host who is never mean about a wrong guess and stays in character. It says nothing about the rules, the Commands, or how it speaks.

The example configs name it ([app.md](app.md)). It is the one part of the persona meant to be edited: changing it, or pointing a config at another file, changes who the host is without touching the game. The other parts ship inside the package because they must match the code.

### What each fragment says

Every fragment is written in the second person and stands on its own under its own heading, so any combination reads as one prompt.

- **`speaking_aloud.md`.** What the players hear goes inside a `<say>` tag; text outside it is private thinking. Lines are short and natural to hear: a sentence or two, no lists, no emoji, numbers said as words. It also teaches the host to let itself finish: a new `<say>` cuts off the one still being spoken, and a Command completing gives the host a turn while it speaks. So while its `say` is running it says nothing new and starts nothing that can wait, it writes a `<next>` note to be called back when its speech ends, and it cuts itself off only on purpose (a right guess, a player asking to stop). The written voice has no such rule: its lines are delivered at once.
- **`speaking_text.md`.** What the players read goes inside a `<say>` tag; text outside it is private thinking. Lines are short, as in a chat.
- **`hearing_speech.md`.** The players speak; each utterance arrives whole. Speech recognition mishears: a guess that sounds like the answer may well be the answer, and an utterance that makes no sense can be ignored or asked again. Several people may be talking.
- **`hearing_typed.md`.** The players type; each line arrives as written.
- **`reachy.md`.** The body rules for a Reachy Mini: always celebrate a right guess with `celebrate`, before a word about it (the stop and the celebration first, the announcement and `end_round` in the turn the emotion's completion gives); keep `play_emotion` for a few other real moments (the reveal, a very near miss), never for an ordinary wrong guess; never speak and play an emotion in the same turn, since the emotion has its own sound and moves the head; do things that depend on one another in order, across turns; only claim to be doing what a Command's result confirms. The emotion names and the players in view are listed by the body's own addendum, which follows.

The computer's own addendum is left out. Without a voice it says the replies are read while "the person still talks to you out loud", which is wrong when the players type; how the replies reach the players is what parts 3 and 4 already say, from the capabilities.

The speaking fragments both teach the same `<say>` tag. That is deliberate: the host always speaks the same way, and only where the words go differs ([session.md](session.md), "The text voice").

`reachy.md` is adapted from WICA Interaction's robot persona, which is one whole file and not a reusable fragment. The text is duplicated for now. Its paragraphs that depend on a capability sit between `<!-- if acts -->` (or `perceives`) and `<!-- end -->`; the assembly keeps them, without the markers, or drops them.

`clear_drawing` is the one game Command the rules do not teach: it is a picture-only reset outside the round's flow. A test checks that every other Command, and only names that exist in the code, appear in the rules.

### Invariants

- A fragment never names a Command or a World entry the session does not have. `reachy.md` names only Commands the robot's embodiment registers; parts that depend on `acts` or `perceives` are separate paragraphs the assembly drops when the capability is false.
- No part mentions a setup the session is not in: "if you have a robot body…" never appears.
- The assembled text contains no unfilled placeholder.

## Open questions

- **Reusing WICA Interaction's body rules.** If its personas become modular, `reachy.md` is replaced by its fragment and the duplication goes.
- **Language.** The fragments are in English; the host can still speak another language if its character says so. Translated fragments are not planned.
- **A character per body.** One character serves every setup. A robot-specific character (a small robot who loves to draw) is a matter of pointing the config at another file, not a feature.
