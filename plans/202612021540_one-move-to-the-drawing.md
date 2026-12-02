# One move to the drawing

**Status:** Done

Implements `specs/game.md` and `specs/commands.md` ("One move to the drawing"): the item, its generation and its playback are one Command, `draw_item`, and the host is taught to issue it with `set_category` in one response. It leaves the drawing engine, the countdown and the end of a round untouched.

## Scope

- `src/pictionagent/commands.py` — `draw_item` replaces `set_item`, `generate_drawing` and `start_drawing`; its guards, the drawing-turn counter, its handling of a cancellation
- `src/pictionagent/world.py` — `DrawingStatus.GENERATING` replaces `READY`; the `choosing` phase line
- `src/pictionagent/conversation.py` — the masked Command is `draw_item`
- `src/pictionagent/persona/game_rules.md` — the `choosing` phase in two moves, in one response when the category is clear
- `tests/test_commands.py`, `tests/host.py`, `tests/test_controller.py`, `tests/test_conversation.py`, `tests/test_persona.py`, `tests/test_world.py` — the above
- `tests-e2e/scenarios.py` — the Commands a round is walked through
- `specs/game.md`, `specs/commands.md`, `specs/world.md`, `specs/page.md`, `specs/e2e.md`, `specs/configuration.md`, `specs/_overview.md`

## Steps

1. `draw_item(item)`: refuse an empty item, a picture already being generated, a round that already has its drawing or is resolved; write the secret and `generating`; generate in a worker thread; on failure, back to unset and a sentence; on success, unless the round moved on meanwhile, write the payload and `running`, play it, write `done` or `stopped`, and reply as `start_drawing` did.
2. The drawing-turn counter, moved by `draw_item` and by every reset of the drawing, so a picture arriving late is dropped.
3. A cancelled `draw_item`: `generating` back to unset, `running` to `stopped`.
4. The game rules, the phase line and `set_category`'s reply teach the two moves and the single response.
5. The fake host of the fast tier and the end-to-end scenarios follow the new Commands.

## Verification

- `uv run pytest tests/test_commands.py`: a picture arriving after the round ended or restarted is not drawn; a second call while generating is refused; a failed or cancelled generation leaves the host able to draw again.
- Lint, type check, the full fast tier.
- Live: the typed setup's end-to-end rounds, and a timed real round (Haiku, the real generator) from the player's line to the first segment, against the 9.2 to 10.6 s measured before.
