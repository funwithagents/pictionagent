---
code:
  - src/pictionagent/capabilities.py
tests:
  - tests/test_capabilities.py
---

# Capabilities

**Status:** Implemented

## Purpose

What a given session can do: whether the host is heard or read, whether the players are heard or type, and which body the host has. It is one small frozen record, computed once per session, and it is the only thing through which the config's optional sections influence the rest of the app.

It exists so that the game stays one game. The World, the Commands and the drawing never read it. Only the persona ([persona.md](persona.md)) and the page ([page.md](page.md)) do, and the session build ([session.md](session.md)) produces it.

## Decided

### The record

```python
Body = Literal["computer", "reachy", "none"]


@dataclass(frozen=True)
class Capabilities:
    body: Body
    speaks_aloud: bool
    hears_speech: bool
    acts: bool
    perceives: bool
```

| Field | True when | Consumed by |
|---|---|---|
| `body` | Which body was entered: `reachy` or `computer`; `none` only when not even the computer could be entered | The persona's body fragment; the page's body panel |
| `speaks_aloud` | The entered body has a voice: always on the robot, on the computer only with a `tts` section | The persona's speaking fragment |
| `hears_speech` | The ASR engine was built | The persona's hearing fragment; the page's speech panel |
| `acts` | The body returned at least one Command | The persona's body fragment |
| `perceives` | The body returned at least one input | The persona's body fragment |

### Computed from what started, not from what was asked

```python
def capabilities(body: Embodiment | None, *, kind: Body, voiced: bool, speech_ready: bool) -> Capabilities
```

The record is computed **after** the body has been entered and the ASR engine built, from what actually came up:

- A `reachy` section whose robot cannot be reached gives the computer instead, without a voice ([session.md](session.md), "Build"): `body = "computer"`, `speaks_aloud = False`. The host is told it writes its lines, and the game is playable by typing. The reason is on the page's banner.
- `voiced` is whether the entered body has a voice by its config: the robot always, the computer only with a `tts` section. Without one, WICA Interaction's computer has a text-only `say` and nothing is spoken, so `speaks_aloud` is false.
- An `asr` section whose engine cannot be built gives `hears_speech = False`.
- `acts` and `perceives` are read from the entered body's `commands()` and `inputs()`, not assumed from its kind: a robot with no face detector configured perceives nothing, and its fragment must not describe players it cannot see.

So the persona never describes a sense or a body the session does not have, whatever the config intended.

### What it deliberately does not say

- **Whether the voice works.** Both of WICA Interaction's embodiments keep their voice wired when its engine failed to build, and the voice then answers each line with the error. `speaks_aloud` therefore follows the config, not the voice's health. The players still read the host's lines on the page, and the banner says the voice is down.
- **Anything about the game.** There is no "can draw" or "can score" here; the game's features are not optional.

## Open questions

- **A voice that failed.** Telling the host it is read, not heard, when its voice is down would need the embodiment to expose the voice's health. Deferred; to raise with WICA Interaction.
- **Future capabilities.** Hand signs and a physical drawing surface would each add a field. The record is meant to grow by fields, never by a mode.
