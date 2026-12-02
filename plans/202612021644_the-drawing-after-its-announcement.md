# The drawing after its announcement, the robot's reaction before its words

**Status:** Done

Implements `specs/game.md` ("Few moves to the drawing", "A right guess") and `specs/commands.md`: after real play on the robot, the drawing started while the host was still announcing it, wrong guesses got long answers, and a right guess was announced before the drawing stopped and the robot reacted. It orders these through the agent's own steps: no Command waits on the host's voice or body, and the order of a body's reaction and the host's words is that body's rule, not the game's.

## Scope

- `src/pictionagent/commands.py` — `draw_item` split into `prepare_drawing(item)` and `start_drawing()`
- `src/pictionagent/commands.py`, `src/pictionagent/controller.py` — the `announced_drawing` response guard and its registration
- `src/pictionagent/world.py` — `DrawingStatus.READY` back, in `choosing`; the `choosing` phase line
- `src/pictionagent/conversation.py` — the masked Command is `prepare_drawing`
- `src/pictionagent/persona/game_rules.md` — the `choosing` phase in three moves; a wrong guess answered in a few words
- `src/pictionagent/persona/reachy.md` — a right guess: the stop and the emotion first, the words in the next turn
- `tests/`, `tests-e2e/scenarios.py` — the above
- `specs/game.md`, `specs/commands.md`, `specs/world.md`, `specs/persona.md`, `specs/page.md`, `specs/e2e.md`, `specs/configuration.md`, `specs/_overview.md`

## Steps

1. `prepare_drawing(item)`: `draw_item` up to the picture, ending at `ready`; its reply asks for `start_drawing` with nothing added. `start_drawing()`: refused unless `ready`, plays the picture, writes `done` or `stopped`.
2. The guards follow: no second picture while one is generated or ready, a late picture dropped, a cancelled generation back to unset, a cancelled drawing `stopped`.
3. The robot's fragment alone orders a right guess on its body: the stop and the emotion in a first turn, in silence, the words and `end_round` in the turn the emotion's completion gives. The game's rules and Commands say nothing of that order.
4. The game rules ask for short answers to wrong guesses.
5. A response guard, `announced_drawing`, registered by the controller: a response that calls `prepare_drawing` without a word to the players is sent back once.
6. In `idle` the host says hello, mentions the game once and chats; a game starts only when a player asks (the game rules and the phase line).

## Verification

- `uv run pytest tests/test_commands.py`, then lint, type check and the full fast tier.
- Live, the typed setup: the end-to-end rounds, and a timed round with a wrong then a right guess, reading the order of the stop, the words and the end of the round.
- Not checked here: the robot's emotion before its words, which needs the spoken robot setup.
