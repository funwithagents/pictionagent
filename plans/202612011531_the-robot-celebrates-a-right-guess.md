# The robot celebrates a right guess

**Status:** Done

Implements the update to `specs/persona.md` (the `reachy.md` bullet): after real play, a right guess should always get an emotion from the robot, where the rules only allowed one.

## Scope

- `src/pictionagent/persona/reachy.md` — celebrating a right guess is expected; the two-turn order (announce and end the round with a `<next>` note, then the emotion); other emotions kept rare, none for an ordinary wrong guess
- `tests/test_persona.py` — the rule is there for a robot that acts, and absent otherwise

## Steps

1. Rewrite the emotions bullets and the end of "One body" in `reachy.md`, inside the paragraph kept only when the robot acts.
2. Tests.

## Verification

Lint, type check, the fast tier.

**Result (2026-12-01):** 240 fast tests pass. Not yet checked on the simulator: whether the robot plays the emotion in real rounds.
