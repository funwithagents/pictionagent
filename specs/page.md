---
code:
  - src/pictionagent/board.py
  - src/pictionagent/conversation.py
  - src/pictionagent/page.py
tests:
  - tests/test_board.py
  - tests/test_conversation.py
  - tests/test_page.py
---

# Page

**Status:** Implemented

## Purpose

What is on screen. One Gradio page serves the players and the person running the game: the game in the middle, the panels of whichever modules are on, and the debug panels.

The page is built in three layers, and only the last one knows Gradio:

1. **The controller** ([session.md](session.md)) owns the session and exposes one `snapshot()` returning a frozen `GameView`.
2. **Render functions** in `page.py` turn a view into Markdown, HTML or SVG. They are pure: a value in, text out.
3. **The Blocks** in `page.py` are widgets, timers and handlers, each handler a single call to the controller or to a render function.

So what the page shows is tested by driving the controller over fakes and calling the render functions on plain values, with no browser.

`board.py` is the part of the controller that follows the drawing and the round. `conversation.py` says how the game's entries and Commands read in the conversation, including the redaction of the secret.

## Decided

### The layout

One page, top to bottom:

1. **The banner**, when the session has `missing` lines.
2. **The speech panel**, when the session hears speech: the recogniser's status and the mute button, at the top so the mute is always in reach.
3. **The game surface**, two columns, the left one sized to be no taller than the conversation (the canvas shown at 300 px, the reveal's picture below it):
   - **Left: the round.** The canvas; above it the current category and the phase in plain words ("Drawing…", "10 seconds left to guess", "Round over"); once the round is resolved, the reveal next to the canvas: the picture the drawing was traced from and the item's name.
   - **Right: the conversation.** WICA's transcript panel: what the players said, and each of the host's reactions with its spoken lines, its private text and its Commands. Below it a text box and a Send button. Typing always works, whatever the modules.
4. **The body panel**, for a robot.
5. **The debug panels**, behind a checkbox.

### The view

```python
@dataclass(frozen=True)
class GameView:
    running: bool
    missing: tuple[str, ...]
    capabilities: Capabilities
    round: RoundView
    speech: SpeechView | None  # None when the session does not hear speech
```

| Part | Fields | From |
|---|---|---|
| `RoundView` | `segments`, `category`, `phase`, `outcome`, `reveal`, `version` | The board (below) |
| `SpeechView` | `running`, `mic_error`, `partial_text`, `muted` | The ASR bridge's status; the session's mute ([session.md](session.md)) |

`GameController.body_view()` is separate: it returns the body's camera frame and status line, or `None` without a body. A frame is large and is read on its own timer, so that encoding it never delays the rest.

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

- `drawing_cleared` empties `segments`.
- It is written from the session's loop and read from the page's threads, so it is thread-safe.

### The render functions

| Function | Input | Output |
|---|---|---|
| `banner_markdown` | `missing` | The warning block, or nothing |
| `canvas_svg` | `segments` | The segment list as inline SVG in the 512×512 space, scaled to the column |
| `round_markdown` | `category`, `phase`, `outcome` | The category and the phase in plain words |
| `reveal_view` | `reveal` | The image and the item's name, or nothing |
| `speech_markdown` | `SpeechView` | The recogniser's status, the mic's health, the partial text; when muted, that the host hears nothing until unmuted |
| `mute_label` | `SpeechView` | The mute button's label: "Mute microphone", or "Unmute microphone" when muted |
| `body_markdown` | `BodyView` | The body's status line |

`render(view)` turns one `GameView` into every surface's content (`Surfaces`), and `changed(new, old)` says which differ from what a browser tab last received, kept per tab in a `gr.State`: the canvas and the reveal by `RoundView.version`, the others by their text. A timer tick sends only those, skipping the rest. Text from the session (a banner line, a category, what was heard) is escaped for Markdown, quotes left as they are.

### The conversation (`conversation.py`)

The conversation is WICA's own transcript (`TranscriptLog` and its panel), which the controller builds over the agent. Pictionagent adds one thing: the **display hook** WICA's transcript accepts, `display_entry(entry)`, which says how an entry reads:

| Entry | Shown as |
|---|---|
| `player_utterance` | The utterance, as the players' side of the conversation |
| A `set_item` execution | `set_item(item=«hidden»)`, whatever its state |
| Any other Command execution, any body input | WICA's default, or the body's own label for its entries |

### The secret

The secret is kept off the players' view by **redaction**, in two places:

- **In the conversation**, `set_item`'s argument is hidden. The Command still shows, so the players see that the host has chosen something. Two things do it: `mask_secret` subscribes to the agent's instrumentation events before the transcript does and replaces the argument in the copy every later subscriber receives, which WICA allows without touching what the Command itself gets; and the display hook hides it again on every later state of the Command. Without the first, the transcript would draw the raw argument when the Command starts. `set_item`'s reply does not repeat the item, since the transcript shows each result in clear.
- **On the board**, the item and the image are revealed only once `round_outcome` is set, and are read at that moment. Before that, `reveal` is `None`.

What redaction does not cover:

- **The host's spoken lines.** That is the host's to guard: it is taught never to say the item ([game.md](game.md)).
- **The host's private text.** The transcript shows what the model writes outside its `<say>` tag, and there is no hook on it. The game rules therefore tell the host never to write the item anywhere in its response, private text included, and to pass it to `set_item` only.
- **The debug panels**, which are unredacted by design (below).

### The module panels

Drawn only when the capability is there ([capabilities.md](capabilities.md)):

| Panel | When | Shows |
|---|---|---|
| Speech | `hears_speech` | The recogniser's status, the mic's health, the partial text of what is being said, and the mute button |
| Body | `body` is `reachy` | The robot's view: its camera frame and its status line. The computer shows nothing of its own in v1: no camera without hand signs |

### The mute button

In the Speech panel, at the top of the page, one button mutes and unmutes the microphone. A click is a single call, `controller.set_muted(...)` with the opposite of the snapshot's `muted`, and the handler returns the new label and status so the click shows at once.

The mute is the session's, so the button's label and the panel's status come from the snapshot like every other surface: a tab where the button was not clicked catches up on its next tick. A stopped microphone is reported ahead of the mute.

### The debug panels

Behind a "Show debug panels" checkbox, off by default, are two of WICA's own Gradio panels, unredacted:

- the World state, live, `secret_item` included;
- the last reaction's prompt and instrumentation.

They show the secret. The checkbox is the line between the players' view and the operator's; whoever runs the game on a shared screen leaves it off.

### What is not ours to test

WICA's transcript and debug panels are Gradio components with their own timers; the page mounts them over the presenters the controller holds. They are tested in WICA. This app tests the display hook it hands them.

## Open questions

- **Private text naming the secret.** The instruction in the game rules is a mitigation, not a guarantee. If play shows the host slipping, the conversation needs a way to hide private text, which WICA's transcript does not offer today.
- **A separate players' screen.** One page relies on redaction and on the operator leaving the debug toggle off. A second, read-only page for the players (the game surface alone) would remove that reliance. Deferred until the game is played in front of people.
- **Smoother drawing.** Segments arrive in the browser in batches at the timer's rate. Animating them in the browser would look better; the board's segment list is already what such a canvas would consume.
- **Editing the config on the page.** There is no Setup or Secrets tab: the config is a file and the keys are environment variables ([app.md](app.md)). To add later if wanted.
