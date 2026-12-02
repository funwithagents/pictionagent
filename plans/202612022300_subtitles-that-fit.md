# Subtitles that fit

**Status:** Done

Implements `specs/page.md` ("The Game tab", the subtitles): a line longer than two lines of the row was cut. Its font now shrinks until it fits, in a row of the same height.

## Scope

- `src/pictionagent/page.py` — `subtitles_html` without the line clamp, each half a fixed-height box marked `data-fit`; `FIT_SUBTITLES_JS`, attached to the row
- `tests/test_page.py` — the long line whole in its box
- `specs/page.md`

## Steps

1. Each half: a box of 56 px (two lines at 20 px), its text whole inside it.
2. The script: for each box, start at 20 px and shrink one pixel at a time, down to 9, while the text overflows; run on load, on every change of the row, on every resize.

3. The 🤖 and the 👤 leave the text: each is a badge on the top edge of its half, there before anything is said. The board gives up the 22 px the badges and the taller halves add under it (`GAME_SIZE` `calc(100vh - 362px)`, `GAME_REVEALED_SIZE` `407px`), so a 1400×900 window shows no scrollbar.

## Verification

- Lint, type check, the fast tier.
- In a browser (headless Chromium over a page mounting the row as the game does): short lines stay at 20 px; two lines of about 175 characters come down to 15 px in a 1400 px window, 12 px at 800 px, 9 px at 500 px, never cut; back to 20 px when the lines are short again.
