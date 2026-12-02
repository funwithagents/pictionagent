# Subtitles under the board and the countdown on it

**Status:** Done

Implements `specs/page.md` ("The Game tab", items 3 "The countdown" and 4 "The subtitles"; "The conversation", `LastLines`; the board's `grace_left`), with `grace_ends_at` in `specs/world.md` and `specs/commands.md`. Delivers a row under the Game tab's board showing what the host last said (left) and what the players are saying or last said (right), in every setup; and a countdown badge over its top corner while the grace period runs. Leaves out fading stale lines (an open question).

## Scope

- `src/pictionagent/world.py` — `grace_ends_at`, internal
- `src/pictionagent/commands.py` — `start_grace_period` writes it before `running`; `start_round` clears it
- `src/pictionagent/board.py` — `RoundView.grace_left`
- `src/pictionagent/conversation.py` — `LinesView` and `LastLines`: the players' last line from `player_utterance`, the host's from output Commands
- `src/pictionagent/controller.py` — builds `LastLines` over the agent; `GameView.lines`
- `src/pictionagent/page.py` — `subtitles_html`; `Surfaces.game_subtitles`; the band's element laid over the canvas and its styles
- `tests/test_commands.py`, `tests/test_board.py`, `tests/test_conversation.py`, `tests/test_controller.py`, `tests/test_page.py` — the lines through the controller over the fake host, and the band's rendering

## Steps

1. **`LastLines(wica)`**: an async World listener on `player_utterance` keeps the last non-empty value; a subscriber to `on_agent_command` keeps `args["text"]` of an event with `is_output`, stripped, when not empty. Both under a lock; `snapshot()` returns a frozen `LinesView(player, host)`.
2. **The controller**: builds it in step 10 beside the transcript; `GameView.lines` defaults to an empty `LinesView` (a degraded controller has none).
3. **`subtitles_html(lines, speech)`**: a flex row the page's width, two halves of a fixed two lines' height (`SUBTITLE_LINES`), text clamped there and escaped: the host's on the left with 🤖, the players' on the right, right-aligned, with 👤, the partial text in italics when there is one, else their last line. A half with text gets a faint ground; an empty one is drawn empty, so the row's height never changes.
4. **The page**: `Surfaces.game_subtitles`, sent when its text changes, in a `gr.HTML` under the board's row. `GAME_SIZE` and `GAME_REVEALED_SIZE` take the row's room off the window's height (`calc(100vh - 340px)`, `385px`).
5. **The countdown**: `grace_ends_at` (UTC `datetime`, `include_in_prompt=False`) written by `start_grace_period` just before `running`, cleared by `start_round`; `GameBoard.snapshot()` computes `grace_left` (ceil of the seconds left, floored at 0) while `grace_status` is `running`. `countdown_html(grace_left)` draws a badge, red at 5 seconds and under, in its own `gr.HTML` (class `game-countdown`) placed at the top of the canvas's column; `Surfaces.game_countdown` is sent when its text changes. Gradio resets margins and padding inside an HTML element, so the badge is inset by relative positioning.
6. **Tests**: `LastLines` keeps the last non-empty utterance and the last output line, ignoring a tool Command; the controller's snapshot carries the typed line and the fake host's said line after a turn; `subtitles_html` keeps two empty halves' height with nothing said, the host left and the players right, the partial ahead of the last line, the text escaped; a tick sends the band and not the canvas when only the partial changes; `start_grace_period` writes the end and `start_round` clears it; the board's `grace_left` while running and `None` once stopped; the badge empty without a countdown and red at the end; a tick sends the badge and not the canvas when only a second passes.

## Verification

- `uv run ruff check .`, `uv run ruff format .`, `uv run pyright`, `uv run pytest`.
- Headless Chrome screenshots over a stubbed snapshot, while drawing and once revealed: the band sits on the canvas's bottom edge, as wide as it.

Mark this plan `Done` (here and in [_index.md](_index.md)) only once all pass; then `specs/page.md` returns to `Implemented`.

**Result (2026-12-02):** lint and type check clean; 258 fast tests pass. Screenshots in headless Chrome at 1400×900 over a stubbed snapshot: the subtitles row under the board, the host on the left and the players on the right, a long host line on two lines, with no scrollbar while drawing or beside a reveal; the countdown badge in the top corner at 12 s (dark) and 3 s (red). Not checked in a live round.
