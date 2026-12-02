# A celebrate Command

**Status:** Done

Implements `specs/commands.md` ("The celebration"): on a right guess the robot calls one Command, `celebrate`, which plays a short happy emotion picked among a configured list, instead of choosing a name in the whole emotion library with `play_emotion`. `play_emotion` stays for the other moments.

## Scope

- `src/pictionagent/config.py` — `game.celebration_emotions`, with its default
- `src/pictionagent/commands.py` — `build_celebrate(play_emotion, emotions)`
- `src/pictionagent/controller.py` — registers `celebrate` when the body's Commands include `play_emotion`
- `src/pictionagent/persona/reachy.md` — a right guess calls `celebrate`; `play_emotion` for the other moments
- `tests/test_commands.py`, `tests/test_controller.py`, `tests/test_config.py`, `tests/test_persona.py`
- `specs/commands.md`, `specs/configuration.md`, `specs/persona.md`, `specs/session.md`

## Steps

1. The default list: the happy emotions of the Reachy Mini library lasting under 3.5 s, read from the library's recordings (`success1` 2.3 s, `success2` 2.4 s, `enthusiastic1` 2.7 s, `enthusiastic2` 3.4 s, `proud3` 3.4 s).
2. `build_celebrate`: a random emotion of the list, never the last one played when there is a choice, the next one when the body refuses a name, the body's reply when none plays.
3. The controller registers it next to the body's `play_emotion`.
4. The robot's fragment names `celebrate` for a right guess.

## Verification

Lint, type check, the fast tier. Not checked here: the emotions on the robot or its simulator.
