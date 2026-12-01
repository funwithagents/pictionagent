# A talkative host and a slower round

**Status:** Done

Implements the updates to `specs/commands.md` ("Replies say what comes next"), `specs/game.md` ("The host talks the players through it", the timing defaults), `specs/configuration.md` (the defaults of `grace_seconds` and `segment_delay_ms`) and `specs/drawing.md` (the default pace), after the first real play: the host made many moves without a word, the drawing finished in under three seconds, and the countdown after it went unannounced and too short.

## Scope

- `src/pictionagent/persona/game_rules.md` — the talk-through rule, and what to say at each step
- `src/pictionagent/commands.py`, `src/pictionagent/controller.py` — each reply names the next move and what to tell the players; `build_commands` takes `grace_seconds` (added to the plan after the first real check: the rule alone did not make the host talk)
- `src/pictionagent/config.py`, `src/pictionagent/drawer.py` — the defaults: 250 ms per segment, a 20-second countdown
- `config.*.example.json` — the examples' countdown at 20 seconds
- `tests/test_persona.py`, `tests/test_config.py` — the rule present; the new defaults

## Steps

1. Rewrite the phases of `game_rules.md` so each move names its line, and add the rule that no move is silent, with the start of the drawing and of the countdown always announced.
2. Change the two defaults, and the examples' `grace_seconds`.
3. Tests.

## Verification

Lint, type check, the fast tier; the typed computer's rounds pass for real, and its transcript shows a spoken line with each move.

**Result (2026-12-01):** 239 fast tests pass; the typed computer's rounds pass. In real rounds at the new defaults the drawing takes about 15 s and the countdown 20 s. With the rule in the prompt alone, Claude Haiku 5.5 still started the drawing and the countdown without a word; with the replies naming what to tell the players, it announces every step. gpt-oss-120b (the examples' model, through Cerebras) stays silent at every move with either: it makes one tool call per step and never writes a line beside it, with the voice as a tag or as a tool call. Which model the examples name is left to decide.
