# Capabilities, persona and the text voice

**Status:** Done

Implements `specs/capabilities.md`, `specs/persona.md`, the game-rules fragment of `specs/game.md`, and "The text voice" of `specs/session.md`. Delivers the three small pieces the controller composes: what a session can do, the prompt assembled from it, and the voice used with no body. Leaves out the controller itself.

## Scope

- `src/pictionagent/capabilities.py` — `Body`, `Capabilities`, `capabilities(...)`
- `src/pictionagent/persona.py` — `assemble_persona(...)`
- `src/pictionagent/persona/game_rules.md`, `speaking_aloud.md`, `speaking_text.md`, `hearing_speech.md`, `hearing_typed.md`, `reachy.md` — the packaged fragments
- `prompts/host.md` — the default host character
- `src/pictionagent/text_voice.py` — `say`
- `tests/fakes.py` — `FakeEmbodiment`, shared with the controller plan
- `tests/test_capabilities.py`, `tests/test_persona.py`, `tests/test_text_voice.py`
- `AGENTS.md` — project-map rows for the three modules, and a top-level row for `prompts/`

## Steps

1. **`capabilities.py`.** The frozen record and `capabilities(body, *, kind, speech_ready)`: `body` is `kind` when a body was entered and `none` otherwise; `speaks_aloud` when a body was entered; `acts` and `perceives` from the body's `commands()` and `inputs()`.
2. **`tests/fakes.py`.** A `FakeEmbodiment` satisfying WICA Interaction's `Embodiment` protocol structurally, with settable voice, mic, Commands, inputs, addendum and missing lines, and an `enter` that can be made to raise. It records what was said through its voice.
3. **The fragments.** Write the six files as the spec describes each. `game_rules.md` follows the six points of `specs/game.md` ("What the game-rules fragment says"), names Commands and entries exactly as the Commands and World specs do, and has the one `{grace_seconds}` placeholder. In `reachy.md`, the parts that depend on acting and on perceiving are separate paragraphs, each under a marker the assembly can drop.
4. **`prompts/host.md`.** The default character: warm, brief, playful, never mean, in character; nothing about rules, Commands or how it speaks.
5. **`persona.py`.** `assemble_persona(character, capabilities, *, grace_seconds, body_addendum)`: the six parts in order, the fragments read from the package with `importlib.resources`, the placeholder filled, the conditional paragraphs of `reachy.md` kept or dropped.
6. **Package data.** Make sure the build includes `persona/*.md`; check with an installed wheel, not only the source tree.
7. **`text_voice.py`.** `say(text)` reading the `OutputStream` to its end, returning `"OK"`, or WICA Interaction's `EMPTY_UTTERANCE` reply for an empty or whitespace tag. Its docstring is the sentence the model is taught.
8. **Project map.** Add the rows to `AGENTS.md`.

## Tests

`tests/test_capabilities.py`, over `FakeEmbodiment`:
- no body gives `none`, not speaking aloud, not acting, not perceiving;
- an entered body gives its kind and speaks aloud; `acts` and `perceives` follow what it returns, each independently;
- `hears_speech` follows `speech_ready` whatever the body.

`tests/test_persona.py`:
- for each combination of capabilities, the assembled text contains exactly the fragments the table selects, in order, and none of the others;
- the character comes first and is included verbatim;
- `{grace_seconds}` is replaced by the value, and no `{` placeholder is left in any combination;
- with a Reachy body that does not act, no paragraph names a robot Command; with one that does not perceive, no paragraph mentions seeing players;
- the body's addendum is last when given and absent when empty;
- every Command name and entry key in `game_rules.md` exists in `build_commands` and `world.py`, and every game Command is named in it (so the rules and the code cannot drift apart silently);
- the secret rule, including "nowhere in your response", is present.

`tests/test_text_voice.py`:
- a stream of several chunks returns `"OK"` after the stream is exhausted;
- an empty and a whitespace-only stream return the empty-utterance reply.

## Verification

`uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`, `uv run pytest`. Then set `specs/capabilities.md`, `specs/persona.md` and `specs/game.md` to `Implemented`. `specs/session.md` stays `Stable` until the controller plan.
