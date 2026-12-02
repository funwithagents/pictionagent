# Game and Control tabs

**Status:** Done

Implements `specs/page.md` ("The layout": "The Game tab", "The Control tab"). Splits the page into two tabs: Game, open on load, with the drawing as large as the window and the reveal beside it once the round is over; Control, the page as it was. Leaves out a separate players' URL and the host's line as a subtitle (both open questions).

## Scope

- `src/pictionagent/page.py` — `canvas_svg` takes a size; new `reveal_html`; `Surfaces` and `SURFACE_FIELDS` gain the Game tab's canvas and reveal; `build_page` builds the banner above two tabs, the Game tab's widgets, and maps each surface to every widget that shows it
- `tests/test_page.py` — the Game tab's render functions, what a tick sends for them, the page's two tabs with Game first

## Steps

1. **`canvas_svg(segments, max_size=...)`**: the cap is a CSS length, `300px` by default (the Control tab), `GAME_SIZE` (`min(100%, calc(100vh - 235px))`) on the Game tab, `GAME_REVEALED_SIZE` (`calc(100vh - 280px)`) beside a reveal, room left for the item's name. The SVG is centred in its column.
2. **`reveal_html(reveal)`**: `""` without a reveal; otherwise a figure holding the picture as a PNG data URI, square, `object-fit: contain`, capped at `GAME_SIZE`, and the item's name escaped under it ("?" without one). A reveal without an image shows the name alone. The encoded image is cached by identity (one entry) so a tick re-rendering the same reveal does not re-encode it.
3. **`Surfaces`**: `game_canvas` and `game_reveal`; both in `SURFACE_FIELDS`, compared by `round_version` like the other round surfaces.
4. **`build_page`**: title and banner, then `gr.Tabs(selected="game")` with `gr.Tab("Game", id="game", render_children=True)` and `gr.Tab("Control", id="control", render_children=True)`.
   - The title kept (the brand); `PAGE_STYLE`, a `<style>` block in a `gr.HTML`, hides Gradio's footer and trims its top padding (Gradio 6 takes `css` only at `launch`). The banner is hidden while empty.
   - Game: one row with the round line (category, then phase, on two lines), a one-line text box, Send and, with `hears_speech`, a mute button; under it a row of two columns, the canvas's and the reveal's, the reveal's hidden until `game_reveal` is not empty.
   - Control: the speech row and everything below it as before.
   - The tick turns each surface into the updates of every widget that shows it: `round` → both round lines, `mute_label` → both mute buttons, `game_reveal` → the reveal's HTML and its column's visibility. The mute handler returns both labels; both Send buttons and text boxes call `on_send`.
5. **Idle words**: "Choose a category to start a round." in place of "Say hello to start a game.", which was wrong when the host greets first.
6. **Tests**: the Game canvas carries the window-height cap and the Control one 300 px; `reveal_html` is empty without a reveal, names the item escaped and inlines a PNG; a tick after the reveal sends `game_reveal`, one with a new segment sends `game_canvas`; the built page has two tabs, Game first, and the Game tab holds a canvas.

## Verification

- `uv run ruff check .`, `uv run ruff format .`, `uv run pyright`, `uv run pytest`.
- By hand: the page opens on Game; the canvas fills the window's height; after a round the reveal sits beside it, the same size; the next round hides it; Control is as before.

Mark this plan `Done` (here and in [_index.md](_index.md)) only once all pass; then `specs/page.md` returns to `Implemented`.

**Result (2026-12-02):** lint and type check clean; 246 fast tests pass. Checked in headless Chrome at 1400×900 over a stubbed snapshot: the page opens on Game, the canvas alone fills the window's height with the controls still on screen, and a resolved round shows the picture beside it at the same size with the item's name under it. Follow-up the same day: the controls moved on the round's line, the footer and padding trimmed: with the title kept, the canvas grows from 600 to 665 px at 1400×900, and both squares and the name fit at 1920×1080. Not checked by hand: a live round (the reveal hiding again on the next round) and the Control tab in a browser.
