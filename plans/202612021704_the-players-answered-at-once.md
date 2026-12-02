# The players answered at once, one Command to the drawing

**Status:** Done

Implements `specs/game.md` ("Few moves to the drawing") and `specs/commands.md` ("One move to the drawing"): after choosing a category the players heard nothing until the drawing was nearly ready. The host now answers in a first response of its own, and one Command, `draw_item`, goes from the item to the drawing.

## Scope

- `src/pictionagent/commands.py` — `prepare_drawing` and `start_drawing` merged into `draw_item`; the replies of `set_category` and `start_round`; the guard on `draw_item`
- `src/pictionagent/world.py` — `DrawingStatus.READY` removed; the `choosing` phase line
- `src/pictionagent/conversation.py` — the masked Command is `draw_item`
- `src/pictionagent/persona/game_rules.md` — the `choosing` phase in two responses; the line written before the Commands
- `tests/`, `tests-e2e/scenarios.py` — the above
- `specs/game.md`, `specs/commands.md`, `specs/world.md`, `specs/page.md`, `specs/e2e.md`, `specs/configuration.md`, `specs/_overview.md`

## Steps

1. The game rules: the category recorded and answered in a response of its own, the item in the next; the line written first, then the Commands.
2. `draw_item(item)`: the secret, the generation and the playback in one Command, with the guards and the cancellation handling of the two it replaces.
3. The words that go with `draw_item` kept to a few, so they end before the picture is ready; the rest of the announcement goes with the category.

4. The spoken voice's fragment teaches the host to let itself finish: nothing new said while its `say` runs, a `<next>` note to be called back, cutting itself off only on purpose.

## Verification

- Lint, type check, the fast tier.
- Live, the typed setup: timed rounds, reading when the host first speaks after the players' line, and when the first segment is drawn.
