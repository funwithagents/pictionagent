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
Body = Literal["none", "computer", "reachy"]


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
| `body` | Which body was entered: `reachy`, `computer`, or `none` | The persona's body fragment; the page's body panel |
| `speaks_aloud` | A body was entered: its voice is the output | The persona's speaking fragment |
| `hears_speech` | The ASR engine was built | The persona's hearing fragment; the page's speech panel |
| `acts` | The body returned at least one Command | The persona's body fragment |
| `perceives` | The body returned at least one input | The persona's body fragment |

### Computed from what started, not from what was asked

```python
def capabilities(body: Embodiment | None, *, kind: Body, speech_ready: bool) -> Capabilities
```

The record is computed **after** the body has been entered and the ASR engine built, from what actually came up:

- A `reachy` section whose robot cannot be reached gives `body = "none"`: the host is told it writes its lines, the page draws no body panel, and the game is playable by typing. The reason is on the page's banner.
- An `asr` section whose engine cannot be built gives `hears_speech = False`.
- `acts` and `perceives` are read from the entered body's `commands()` and `inputs()`, not assumed from its kind: a robot with no face detector configured perceives nothing, and its fragment must not describe players it cannot see.

So the persona never describes a sense or a body the session does not have, whatever the config intended.

### What it deliberately does not say

- **Whether the voice works.** Both of WICA Interaction's embodiments keep their voice wired when its engine failed to build, and the voice then answers each line with the error. `speaks_aloud` is therefore true whenever a body is entered. The players still read the host's lines on the page, and the banner says the voice is down.
- **Anything about the game.** There is no "can draw" or "can score" here; the game's features are not optional.

## Open questions

- **A voice that failed.** Telling the host it is read, not heard, when its voice is down would need the embodiment to expose the voice's health. Deferred; to raise with WICA Interaction.
- **Future capabilities.** Hand signs and a physical drawing surface would each add a field. The record is meant to grow by fields, never by a mode.
