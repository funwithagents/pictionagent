---
code:
  - src/pictionagent/capabilities/game/board.py
  - src/pictionagent/app/conversation.py
  - src/pictionagent/app/page.py
tests:
  - tests/capabilities/game/test_board.py
  - tests/app/test_conversation.py
  - tests/app/test_page.py
---

# Page

**Status:** Implemented

## Purpose

What is on screen. One Gradio page serves the players and the person running the game, in two tabs: **Game**, what the players look at, the drawing as large as the screen allows; and **Control**, the conversation, the panels of whichever modules are on, and the debug panels.

The page is built in three layers, and only the last one knows Gradio:

1. **The controller** ([session.md](session.md)) owns the session and exposes one `snapshot()` returning a frozen `GameView`.
2. **Render functions** in `page.py` turn a view into Markdown, HTML or SVG. They are pure: a value in, text out.
3. **The Blocks** in `page.py` are widgets, timers and handlers, each handler a single call to the controller or to a render function.

So what the page shows is tested by driving the controller over fakes and calling the render functions on plain values, with no browser.

`board.py` is the part of the game that follows the drawing and the round, in its package (`capabilities/game/`); the page reads it through the game's `board`. `page.py` and `conversation.py` are the app's (`app/`). `conversation.py` says how the game's entries and Commands read in the conversation, including the redaction of the secret.

## Decided

### The layout

One page, under the product's title, "Pictionagent", kept for the brand whatever room it takes; Gradio's footer and outer padding are trimmed, so the rest of the height goes to the board. Above the tabs, **the banner**, only when the session has `missing` lines: whichever tab is open, it is seen. Then two tabs, **Game** first and open on load.

#### The Game tab

What the players need, and nothing that can show the secret before the round is over:

1. **The top line**, one row: the round line (the current category, and under it the phase in plain words: "Drawing…", "10 seconds left to guess", "Round over"); then the text box and its Send button, so a typed game is played without leaving the tab; then the mute button when the session hears speech.
2. **The board**, one row under it, as large as the window allows. The canvas is square and sized to the window's height as well as its width (no wider than the row, no taller than the window less the title, the tabs and the top line), so it stays on screen whole.
   - Until the round is resolved, the canvas is alone and takes the whole row.
   - Once it is resolved, the reveal appears next to it on the same row: the picture the drawing was traced from, the same size as the canvas, and the item's name under it. The row is then split in two equal halves, and both squares shrink just enough to leave the name on screen. A new round's first clear hides the reveal again.
   - The reveal is drawn as HTML (the picture inlined as a data URI), not as a Gradio image, so that the two squares match.
3. **The countdown**, over the canvas's top-right corner while the grace period runs: a badge with ⏱ and the seconds left, dark, then red for the last five seconds. It is its own element laid over the canvas, so each second redraws the badge alone. It is gone once the countdown ends or is stopped.
4. **The subtitles**, one row under the board, the page's whole width, in two halves:
   - on the left, under a 🤖, what the host last said, written or spoken, from the moment its line is complete;
   - on the right, under a 👤, what the players said: while they speak, the recogniser's partial text, in italics; otherwise their last line, spoken or typed.

   The two emoji are badges on the top edge of their half, not part of the text: they take none of its room, and name each half before anything is said in it.

   Each half keeps the same height, two lines of the largest font (20 px), said or not, so the board never moves when someone speaks; the board is sized to leave the row its room. **A longer text is drawn smaller until it fits**, down to 9 px, so a line is read whole and not cut. The page does that, not the server, since how many words a line holds depends on the window: a short script attached to the row (`FIT_SUBTITLES_JS`, Gradio's `js_on_load`) starts each half at the largest font and shrinks it while its text overflows its box, again whenever the text changes or the window is resized. Without the script, or under 9 px, a text too long is cut at the box. A half with nothing said yet holds its badge alone. The row is its own element, so that a new partial redraws it and not the drawing. It shows what the host says in every setup, which is how a typed game, with no voice, reads the host on the Game tab.

#### The Control tab

The page as it was before the tabs, for the person running the game, top to bottom:

1. **The speech panel**, when the session hears speech: the recogniser's status and the mute button.
2. **The game surface**, two columns, the left one sized to be no taller than the conversation (the canvas shown at 300 px, the reveal's picture below it):
   - **Left: the round.** The round line, the canvas, and once the round is resolved the picture and the item's name.
   - **Right: the conversation.** WICA's transcript panel: what the players said, and each of the host's reactions with its spoken lines, its private text and its Commands. Below it a text box and a Send button. Typing always works, whatever the modules.
3. **The body panel**, for a robot.
4. **The debug panels**, behind a checkbox.

The two tabs show the same snapshot: a surface the two share (the round line, the canvas, the mute label) is rendered once and sent to both. Both tabs render their children on load, so the one not open is up to date when it is opened.

### The view

```python
@dataclass(frozen=True)
class GameView:
    running: bool
    missing: tuple[str, ...]
    round: RoundView
    speech: SpeechView | None  # None when the session does not hear speech
    lines: LinesView  # the last line each side said
```

| Part | Fields | From |
|---|---|---|
| `RoundView` | `segments`, `category`, `phase`, `outcome`, `reveal`, `version`, `grace_left` | The board (below) |
| `SpeechView` | `running`, `mic_error`, `partial_text`, `muted` | `hearing`'s ASR bridge and its mic ([session.md](session.md)) |
| `LinesView` | `player`, `host` | `LastLines` (below, "The conversation"); empty strings before either side has said anything |

Which panels are drawn is read from the controller when the page is built: `hears_speech` and `body` ([session.md](session.md), "The controller"). `GameController.body_view()` is separate: it returns the body's camera frame and status line, or `None` without a body. A frame is large and is read on its own timer, so that encoding it never delays the rest.

### The board (`board.py`)

`GameBoard` subscribes to the `Drawer`'s two events and to the World, and holds what the round surface shows. Its `snapshot()` is the `RoundView`:

| Field | From |
|---|---|
| `segments` | Every segment published since the last clear |
| `category` | `selected_category` |
| `phase` | `game_phase` |
| `outcome` | `round_outcome` |
| `reveal` | The source image and the item, **only when `outcome` is set**; otherwise `None` |
| `version` | Bumped on every change |
| `grace_left` | While `grace_status` is `running`, the whole seconds left until `grace_ends_at`, rounded up and never below 0; otherwise `None`. It moves with the clock, not with `version` |

- `drawing_cleared` empties `segments`.
- It is written from the session's loop and read from the page's threads, so it is thread-safe.

### The render functions

| Function | Input | Output |
|---|---|---|
| `banner_markdown` | `missing` | The warning block, or nothing |
| `canvas_svg` | `segments`, a size | The segment list as inline SVG in the 512×512 space, scaled to the column and capped at the size: 300 px on the Control tab, the window's height on the Game tab |
| `round_markdown` | `category`, `phase`, `outcome` | The category, and under it the phase in plain words. Idle reads "Choose a category to start a round.": the host may greet first, or the players |
| `reveal_view` | `reveal` | The image and the item's name, or nothing (the Control tab) |
| `reveal_html` | `reveal` | The picture as a square the size of the Game tab's canvas and the item's name under it, or nothing; the Game tab shows its column only when there is something |
| `subtitles_html` | `LinesView`, `SpeechView` or `None` | The subtitles row: the host's half on the left, the players' on the right (the partial text ahead of their last line), the same height whether anything is said or not |
| `countdown_html` | `grace_left` | The countdown badge, or nothing without a running countdown |
| `speech_markdown` | `SpeechView` | The recogniser's status, the mic's health, the partial text; when muted, that the host hears nothing until unmuted |
| `mute_label` | `SpeechView` | The mute button's label: "Mute microphone", or "Unmute microphone" when muted |
| `body_markdown` | `BodyView` | The body's status line |

`render(view)` turns one `GameView` into every surface's content (`Surfaces`), and `changed(new, old)` says which differ from what a browser tab last received, kept per tab in a `gr.State`: the canvases and the reveals by `RoundView.version`, the others by their text. A timer tick sends only those, skipping the rest. Text from the session (a banner line, a category, what was heard) is escaped for Markdown, quotes left as they are.

### The conversation (`conversation.py`)

The conversation is WICA's own transcript (`TranscriptLog` and its panel), which the controller builds over the agent. Pictionagent adds one thing: the **display hook** WICA's transcript accepts, which says how an entry reads. It tries the capabilities' own labels first (the session's `entry_labels`: `hearing`'s `🗣️ "…"`, the page's `⌨️ "…"`, the robot's people), then `display_entry(entry)`:

| Entry | Shown as |
|---|---|
| `speech_input`, `typed_input` | Their capability's label, as the players' side of the conversation |
| A `draw_item` execution | `draw_item(item=«hidden»)`, whatever its state |
| Any other Command execution, any other entry | WICA's default, or its capability's own label |

For the Game tab's subtitles, `LastLines` keeps the last line each side said: the last non-empty `speech_input` or `typed_input`, followed by a World listener on each that is registered; and the text of the last output Command (`is_output`), from the agent's `on_agent_command` event, which carries the whole line. It is written from the session's loop and read from the page's threads, so it is thread-safe. The controller builds it over the agent and fills `GameView.lines` from it.

### The secret

The secret is kept off the players' view by **redaction**, in two places:

- **In the conversation**, `draw_item`'s argument is hidden. The Command still shows, so the players see that the host has chosen something. Two things do it: `mask_secret` subscribes to the agent's instrumentation events before the transcript does and replaces the argument in the copy every later subscriber receives, which WICA allows without touching what the Command itself gets; and the display hook hides it again on every later state of the Command. Without the first, the transcript would draw the raw argument when the Command starts. None of `draw_item`'s replies repeats the item, since the transcript shows each result in clear.
- **On the board**, the item and the image are revealed only once `round_outcome` is set, and are read at that moment. Before that, `reveal` is `None`.

What redaction does not cover:

- **The host's spoken lines**, in the conversation and in the subtitles. That is the host's to guard: it is taught never to say the item ([game.md](game.md)).
- **The host's private text.** The transcript shows what the model writes outside its `<say>` tag, and there is no hook on it. The game rules therefore tell the host never to write the item anywhere in its response, private text included, and to pass it to `draw_item` only.
- **The debug panels**, which are unredacted by design (below).

### The module panels

Drawn only when the capability is there ([session.md](session.md), "The controller"):

| Panel | When | Shows |
|---|---|---|
| Speech | `hearing` was added | The recogniser's status, the mic's health, the partial text of what is being said, and the mute button |
| Body | the body is not the computer (`controller.body`), whichever robot it is | The robot's view: its camera frame and its status line. The computer shows nothing of its own in v1: no camera without hand signs |

### The mute button

In the Speech panel of the Control tab, and in the Game tab's controls, a button mutes and unmutes the microphone; the two are the same button twice. A click is a single call, `controller.set_muted(...)` with the opposite of the snapshot's `muted`, and the handler returns the new label and status so the click shows at once.

The mute is the session's, so the button's label and the panel's status come from the snapshot like every other surface: a tab where the button was not clicked catches up on its next tick. A stopped microphone is reported ahead of the mute.

### The debug panels

Behind a "Show debug panels" checkbox, off by default, are two of WICA's own Gradio panels, unredacted:

- the World state, live, `secret_item` included;
- the last reaction's prompt and instrumentation.

They show the secret. The Game tab is the players' view; the checkbox, on the Control tab, is a second line between it and the operator's, and whoever runs the game on a shared screen leaves it off.

### What is not ours to test

WICA's transcript and debug panels are Gradio components with their own timers; the page mounts them over the presenters the controller holds. They are tested in WICA. This app tests the display hook it hands them.

## Open questions

- **Private text naming the secret.** The instruction in the game rules is a mitigation, not a guarantee. If play shows the host slipping, the conversation needs a way to hide private text, which WICA's transcript does not offer today.
- **A separate players' screen.** The Game tab is the players' view, but on the same page as the Control tab. A second, read-only page (its own URL, the Game tab alone) would keep the players from reaching the Control tab at all. Deferred until the game is played in front of people.
- **Lines that grow stale.** The subtitles keep the last line of each side for as long as nobody speaks again. If play shows that confusing, they could fade after some seconds.
- **Smoother drawing.** Segments arrive in the browser in batches at the timer's rate. Animating them in the browser would look better; the board's segment list is already what such a canvas would consume.
- **Editing the config on the page.** There is no Setup or Secrets tab: the config is a file and the keys are environment variables ([app.md](app.md)). To add later if wanted.
