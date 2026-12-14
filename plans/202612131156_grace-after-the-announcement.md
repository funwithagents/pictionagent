# The countdown starts once heard

**Status:** Done

Implements `specs/commands.md` ("The countdown starts once heard"): `start_grace_period` waits until the host's voice has finished the line announcing the countdown, then counts the announced seconds. It leaves the host's rule about speaking while its voice runs unchanged.

## Why

In the end-to-end tier, `test_revealed` stalled on every local run, in the spoken and the robot setups and on `main` as well: the host said "you have 3 seconds left to guess!" (about four seconds of speech) and started a 3-second countdown in the same response. The countdown ended while the line still played; taught to say nothing new while its voice runs, the host let the completion pass, and nothing woke it again, so the round never reached the reveal. Counting from the call also gave players less time than announced, at any duration.

## Scope

- `src/pictionagent/commands.py` — `build_commands` takes `voice_busy`; `start_grace_period` opens the grace phase, waits for the voice (stopped, or 30 s at most), then writes `grace_ends_at` and counts
- `src/pictionagent/capability.py` — `GameCapability` passes `voice_busy` through
- `src/pictionagent/controller.py` — `_voice_busy(wica)`: a call of the output Command still `running` in the World; handed to the game with a spoken voice only
- `tests/test_commands.py`, `tests/test_controller.py` — the countdown waits for the voice and runs its whole length after it; a right guess during the line cancels it; a voice that never finishes does not freeze the round; the voice check
- `specs/commands.md`, `specs/game.md`, `specs/capability.md`, `specs/session.md`

## Steps

1. `voice_busy` through `build_commands` and `GameCapability`.
2. `start_grace_period`: `running` first, then the wait, then `grace_ends_at` and the countdown; a stop during the wait is `cancelled` with no end written.
3. The controller's `_voice_busy`, passed when the voice is spoken.
4. Tests and specs.

## Verification

The two waiting tests fail with the wait disabled and pass with it. Lint, format, type check and the fast tier pass. The end-to-end `test_revealed` passes locally in the spoken and the robot setups.
