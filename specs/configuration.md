---
code:
  - src/pictionagent/capabilities/game/config.py
  - src/pictionagent/app/config.py
tests:
  - tests/capabilities/game/test_config.py
  - tests/app/test_config.py
---

# Configuration

**Status:** Implemented

## Purpose

The one JSON file a session is built from: the game's own section, and a WICA Interaction config, whole, for the agent, the body and what is activated. Implemented in two modules: the `game` section, `GameConfig`, is the game's (`capabilities/game/config.py`); the file and its loaders, `PictionagentConfig`, are the app's (`app/config.py`).

Switching provider, voice, recogniser or body is a file edit, not a code change. Out of scope: how the file is passed to the app ([app.md](app.md)).

## Decided

### Two sections

```json
{
  "game": {
    "categories": ["Animals", "Monuments", "Vehicles"]
  },
  "wica_interaction": {
    "persona_file": "prompts/host.md",
    "wica": { "agent": { "provider": "anthropic", "model": "claude-sonnet-5-5", "api_key_env": "WICA_ANTHROPIC_API_KEY" } },
    "embodiments": { "computer": { "type": "computer" } },
    "activated": { "embodiment": { "name": "computer", "capabilities": [] } }
  }
}
```

| Section | Required | Holds |
|---|---|---|
| `game` | yes | The game's settings (below); `{}` takes every default |
| `wica_interaction` | yes | A WICA Interaction config, exactly as WICA Interaction's app reads it: `persona_file` (the host's character, [persona.md](persona.md)), `wica` (the agent), `embodiments` (the body as one named definition, which may name its own `persona_file`, the body's part of the persona, [persona.md](persona.md), "The body's part"), `capabilities` (`hearing`, as a named definition), and `activated` (the body with the capabilities of its catalogue that are on, then the definitions) |

Any other top-level key is refused. The smallest valid file is the one above: the computer with no voice and no hearing, the game played by typing.

**WICA Interaction checks its own section.** It is loaded with WICA Interaction's `WicaInteractionConfig.from_dict`, so every rule of its own (the body's catalogue, one definition of a type activated, `speech` needing a voice, the robot's `people` needing face detection) is its, with its messages, and its configuration reference documents every field. Pictionagent adds no rule across the two sections. The rules this file used to enforce itself (the robot excluding a second voice and the computer's audio processing, audio processing needing a recogniser) are expressed by WICA Interaction's shape: the voice and the processing are settings of the computer's body.

**What the game uses of it.** The body, of any type WICA Interaction offers (the computer, a Reachy Mini…), its `speech`, `people` and `tracking`, its expressive Command through the body's part of the persona ([celebrate.md](celebrate.md)), and the `hearing` definition. A `hand_signs` definition loads, and is added like any other capability, but the game teaches nothing about signs.

### The `game` section

| Field | Type | Default | Meaning |
|---|---|---|---|
| `categories` | list of non-empty strings, at least one, no duplicates ignoring case | `["Animals", "Monuments", "Vehicles"]` | The fixed list the host chooses from ([game.md](game.md)) |
| `grace_seconds` | integer, 1 to 120 | `20` | The countdown after the drawing ([game.md](game.md)) |
| `segment_delay_ms` | number, 0 or more | `250` | The pace of each drawn segment ([drawing.md](drawing.md)) |
| `n_points` | integer, 3 to 500 | `60` | How many points a drawing is resampled to |
| `hf_token_env` | string | `"PICTIONAGENT_HF_TOKEN"` | The environment variable holding the Hugging Face token used to generate drawings |
Every field has a default, so `{}` is a valid section. An unknown field is refused. `celebration_emotions`, a field of the past, is refused with a message saying where the celebration is now: the body's part of the persona ([celebrate.md](celebrate.md)).

### The loaders

As every config of the family (WICA, WICA Interaction, the engines, the bridge), three classmethods:

```python
@dataclass(frozen=True)
class PictionagentConfig:
    game: GameConfig
    wica_interaction: WicaInteractionConfig
    # On a robot, the same section with the computer as the body, no capability of its catalogue
    # activated: what the session falls back to when the robot cannot be entered. None otherwise.
    fallback: WicaInteractionConfig | None = None

    @classmethod
    def from_dict(cls, data, *, base_dir=None, source=None) -> PictionagentConfig: ...
    @classmethod
    def from_json(cls, text, *, base_dir=None, source=None) -> PictionagentConfig: ...
    @classmethod
    def from_json_file(cls, path) -> PictionagentConfig: ...
```

- **`from_json_file(path)`** reads the file with WICA Interaction's `read_config_file` (a key written twice refused) and calls `from_dict` with the file's directory as `base_dir` and the path as `source`.
- **`from_json(text)`** parses the string the same way and calls `from_dict`.
- **`from_dict(data)`**, in order: refuse an unknown top-level key or a missing section; parse `game`; load `wica_interaction` with `WicaInteractionConfig.from_dict(…, base_dir=base_dir, source="<source>: wica_interaction")`, so its relative paths (the persona file) resolve against this file's directory and its messages name this file and the section; then, when the body is a robot, the fallback ("The fallback", below).
- **One error type.** Everything that can be wrong with a file raises `ValueError`, WICA Interaction's messages unchanged, so the entry point has one thing to catch ([app.md](app.md), "Degraded start").
- **Nothing is resolved here.** No environment variable and no prompt file is read, so a file loads with keys unset. Resolution happens when the session is built.

### The fallback

A robot that cannot be entered (not plugged in, its daemon down) should not leave the players with nothing: the session then plays on the computer, without a voice, so the game stays playable by typing ([session.md](session.md), "Build"). The fallback is loaded with the file, from the same `wica_interaction` section with two changes: `embodiments` becomes `{"computer": {"type": "computer"}}`, so the robot's part of the persona goes with it, and `activated.embodiment` becomes the computer with its three devices (`microphone`, `speaker`, `camera`) and no capability of its catalogue. `activated.capabilities` is kept, so `hearing` is parsed again against the computer's microphone, the default input device. Loading it with the file means a robot's file that the fallback could not serve fails at load, not in the middle of a failed start.

### Secrets

No key is ever stored in the file. Each block names the environment variable holding its key, as its owner prescribes, and the `game` section does the same for the drawing token. A missing variable surfaces when the session is built, as a line on the page's banner saying what to set ([session.md](session.md)).

Without the drawing token the session runs, but `draw_item` cannot generate its picture and no round can be played. The banner says so at start.

## Testing

`tests/capabilities/game/test_config.py` and `tests/app/test_config.py`:

- the three loaders build the same config from a file, its text and its parsed document;
- a missing section, an unknown top-level key, a key written twice, a bad `game` field, each refused with a message naming it; `game.celebration_emotions` refused with the message pointing at the body's part;
- a problem in `wica_interaction` is WICA Interaction's message, naming this file and the section;
- the persona file resolves against this file's directory;
- a robot's file has a fallback on the computer with `hearing` kept and no body capability; a computer's has none;
- each example config and each end-to-end config loads.

## Open questions

- **Editing the config on the page.** A Setup tab that checks the file, asks for missing keys and installs missing extras is deferred; the `game` section would then need a description of its fields for that tab.
