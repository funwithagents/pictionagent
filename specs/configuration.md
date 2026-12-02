---
code:
  - src/pictionagent/config.py
tests:
  - tests/test_config.py
---

# Configuration

**Status:** Implemented

## Purpose

The one JSON file a session is built from: which sections it may hold, who owns each, the rules across them, the game's own section, and the loader that turns the file into typed objects. Implemented in `config.py`.

The config is also what decides the session's capabilities: a section present turns its module on, absent leaves it off ([capabilities.md](capabilities.md)). Switching provider, voice, recogniser or body is a file edit, not a code change. Out of scope: how the file is passed to the app ([app.md](app.md)).

## Decided

### The sections

The file is a JSON object with one key per section. Each section holds exactly the document its owner's loader expects; this app validates only its own.

| Section | Required | Owner | Holds |
|---|---|---|---|
| `wica` | yes | WICA | The agent: provider, model, key variable, and `agent.system_prompt_file`, the host's character ([persona.md](persona.md)) |
| `game` | yes | Pictionagent | The game's settings (below) |
| `asr` | no | `asr-engine` | Speech recognition, as an `engine` block: the module, the mic, segmentation |
| `tts` | no | `tts-engine` | The computer's voice, as an `engine` block; without it the computer writes the host's lines on the page |
| `audio_processing` | no | WICA Interaction | Echo cancellation and noise suppression on the computer's mic |
| `reachy` | no | `reachy-mini-bridge` | The robot: backend, its voice, its face detection |

An absent section and one set to `null` are the same: off. Any other top-level key is refused, so a misspelt section never loads as "that module off".

The smallest valid file, which plays the game by typing:

```json
{
  "wica": {
    "agent": {
      "provider": "anthropic",
      "model": "claude-sonnet-5-5",
      "api_key_env": "WICA_ANTHROPIC_API_KEY",
      "system_prompt_file": "prompts/host.md"
    }
  },
  "game": {}
}
```

### Rules across sections

| Rule | Why |
|---|---|
| `reachy` excludes `tts` | The robot speaks with its own voice, configured in its section. Two voices would mean two bodies. |
| `reachy` excludes `audio_processing` | The robot cancels its own echo in hardware. |
| `audio_processing` needs `asr` | It cleans the mic the recogniser reads. Echo cancellation also needs a voice to cancel: without `tts`, WICA Interaction turns it off by itself, and noise suppression still runs. |

A file breaking one is refused by the loader, with a message naming the rule.

### The `game` section

| Field | Type | Default | Meaning |
|---|---|---|---|
| `categories` | list of non-empty strings, at least one, no duplicates ignoring case | `["Animals", "Monuments", "Vehicles"]` | The fixed list the host chooses from ([game.md](game.md)) |
| `grace_seconds` | integer, 1 to 120 | `20` | The countdown after the drawing ([game.md](game.md)) |
| `segment_delay_ms` | number, 0 or more | `250` | The pace of each drawn segment ([drawing.md](drawing.md)) |
| `n_points` | integer, 3 to 500 | `60` | How many points a drawing is resampled to |
| `hf_token_env` | string | `"PICTIONAGENT_HF_TOKEN"` | The environment variable holding the Hugging Face token used to generate drawings |
| `celebration_emotions` | list of non-empty strings, at least one | `["success1", "success2", "enthusiastic1", "enthusiastic2", "proud3"]` | The emotions `celebrate` picks from on a right guess, on a body that plays emotions ([commands.md](commands.md), "The celebration"). It is in this section because the robot's own is not this app's to extend |

Every field has a default, so `{}` is a valid section. An unknown field is refused.

### The loader

```python
def load_config(path: str) -> PictionagentConfig
```

```python
@dataclass(frozen=True)
class PictionagentConfig:
    wica: WicaConfig
    game: GameConfig
    body: ComputerConfig | ReachyConfig
    asr: ASREngineConfig | None = None
```

- The order is: read and parse the file, unknown section, missing required section, the rules across sections, then each section through its owner's `from_dict`.
- **One error type.** Everything that can be wrong with a file raises `ValueError`, with the owner's message unchanged for a field-level problem, so the entry point has one thing to catch ([app.md](app.md), "Degraded start").
- **Relative paths resolve against the config file's directory**: the character file, a voice file.
- **`body`** is the one field derived across sections, and is never `None`: `reachy` present gives a `ReachyConfig`, otherwise a `ComputerConfig`, its voice the `tts` section or none, with `audio_processing` when present (all features off when absent). These are WICA Interaction's own config classes, which its two embodiments take. The loader fills them itself and does not call WICA Interaction's own loaders, which require speech recognition and accept a different set of sections. It reuses their helpers for reading the file and for the `engine` blocks, and its parser of the `audio_processing` section, which is private to WICA Interaction: a rename there breaks this loader's tests, not a running game.
- **The body without speech recognition.** WICA Interaction's config objects hold its shared sections as an `AppConfig` whose speech-recognition field is required. Without an `asr` section the loader fills it with `ASREngineConfig()`, every field at its default. Nothing reads it: of both embodiments, only the computer's echo canceller does, and the rules across sections allow it only together with `asr`. So a voice or a robot with typed guesses is a valid setup.
- **Nothing is resolved here.** No environment variable and no prompt file is read, so a file loads with keys unset. Resolution happens when the session is built.

### Secrets

No key is ever stored in the file. Each section names the environment variable holding its key, as its owner prescribes, and the `game` section does the same for the drawing token. A missing variable surfaces when the session is built, as a line on the page's banner saying what to set ([session.md](session.md)).

The drawing token is the one exception to "the session opens anyway" worth knowing: without it the session runs, but `prepare_drawing` cannot generate its picture and no round can be played. The banner says so at start.

## Open questions

- **Hand signs.** A `vision` section is refused in v1. Adding it means one more optional section and one more capability.
- **Editing the config on the page.** A Setup tab that checks the file, asks for missing keys and installs missing extras is deferred; the `game` section would then need a description of its fields for that tab.
