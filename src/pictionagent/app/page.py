"""The page (specs/page.md), in two layers over the controller's snapshot.

- **Render functions**, pure: a view in, Markdown, SVG or an image out. ``render`` turns one
  ``GameView`` into every surface's content, and ``changed`` says which surfaces differ from what a
  browser tab last received, so a timer tick sends only those.
- **The Blocks** (``build_page``): widgets, timers and handlers, each handler one call to the
  controller or to a render function. WICA's own panels — the conversation, and behind the debug
  checkbox the World state and the reactions — are mounted over the presenters the controller holds.

Nothing here reads a session's parts directly: everything goes through ``GameController``.
"""

from __future__ import annotations

import base64
import html
import io
from dataclasses import dataclass
from typing import Any

import gradio as gr
from PIL import Image
from wica.contrib.gradio import conversation_panel, reaction_panel, world_state_panel

from pictionagent.app.controller import BodyView, GameController, GameView, SpeechView
from pictionagent.app.conversation import LinesView
from pictionagent.capabilities.game.board import Reveal, RoundView
from pictionagent.capabilities.game.drawer import Segment
from pictionagent.capabilities.game.world import GamePhase, RoundOutcome

TITLE = "Pictionagent"
REFRESH_S = 0.2
CANVAS_SIZE = 512
CONVERSATION_HEIGHT = 520
# On screen the canvas and the reveal's picture stack in one column no taller than the conversation.
CANVAS_DISPLAY_PX = 300
REVEAL_HEIGHT = 180
# On the Game tab the canvas and the reveal are squares as large as the row allows, and short
# enough that the title, the tabs and the top line stay on screen with them.
GAME_SIZE = "min(100%, calc(100vh - 362px))"
# Once revealed, both squares leave room under them for the item's name.
GAME_REVEALED_SIZE = "min(100%, calc(100vh - 407px))"
# The page's own styles: Gradio's padding and footer trimmed, so the Game tab's board gets the
# height. Inline in the page so that it carries them wherever it is launched.
PAGE_STYLE = """<style>
footer { display: none !important; }
.gradio-container { padding-top: 0 !important; padding-bottom: 0 !important; }
.gradio-container > .main, .gradio-container .contain { padding-top: 0 !important; }
/* The countdown's column: the badge is placed against it. */
.game-board { position: relative; }
/* The countdown: a badge laid over the Game canvas's top corner. */
.game-countdown {
  position: absolute !important; left: 0; right: 0; top: 0; z-index: 1;
  pointer-events: none; background: none !important; border: none !important;
}
</style>"""

# --- Render functions -----------------------------------------------------------------------------


def banner_markdown(missing: tuple[str, ...] | list[str]) -> str:
    """The banner listing what could not start, or nothing."""
    if not missing:
        return ""
    lines = "\n".join(f"> - {html.escape(line, quote=False)}" for line in missing)
    return (
        f"> ⚠️ **Some parts could not start.** The game runs with what could.\n{lines}"
    )


def canvas_svg(
    segments: tuple[Segment, ...] | list[Segment],
    max_size: str = f"{CANVAS_DISPLAY_PX}px",
) -> str:
    """The drawing as inline SVG in the generator's 512x512 space, scaled to its column and no
    larger than *max_size* (a CSS length): 300 px on the Control tab, ``GAME_SIZE`` on the Game tab."""
    lines = "".join(
        f'<line x1="{a.x:.1f}" y1="{a.y:.1f}" x2="{b.x:.1f}" y2="{b.y:.1f}"/>'
        for a, b in segments
    )
    return (
        f'<svg viewBox="0 0 {CANVAS_SIZE} {CANVAS_SIZE}" xmlns="http://www.w3.org/2000/svg" '
        f'style="display:block;margin:0 auto;width:{max_size};aspect-ratio:1;background:#fff;'
        'border:1px solid #ccc;border-radius:8px">'
        '<g stroke="#111" stroke-width="4" stroke-linecap="round" fill="none">'
        f"{lines}</g></svg>"
    )


_PHASE_WORDS: dict[GamePhase, str] = {
    GamePhase.IDLE: "Choose a category to start a round.",
    GamePhase.CHOOSING: "The host is choosing what to draw…",
    GamePhase.DRAWING: "Drawing… guess what it is!",
    GamePhase.GRACE: "The drawing is done: last chance to guess!",
    GamePhase.RESOLVED: "Round over.",
}

_OUTCOME_WORDS: dict[RoundOutcome, str] = {
    RoundOutcome.GUESSED: "Round over: guessed!",
    RoundOutcome.REVEALED: "Round over: time ran out.",
    RoundOutcome.CANCELLED: "Round over: stopped.",
}


def round_markdown(
    category: str | None, phase: GamePhase, outcome: RoundOutcome | None
) -> str:
    """The category and where the round is, in plain words."""
    where = _OUTCOME_WORDS[outcome] if outcome is not None else _PHASE_WORDS[phase]
    chosen = (
        f"**Category:** {html.escape(category, quote=False)}"
        if category
        else "_No category yet_"
    )
    # Two lines: the category, then where the round is.
    return f"{chosen}  \n{where}"


def reveal_view(reveal: Reveal | None) -> tuple[str, Image.Image | None]:
    """The end of the round: the item's name and the picture the drawing was traced from."""
    if reveal is None:
        return "", None
    name = html.escape(reveal.item, quote=False) if reveal.item else "?"
    return f"### It was: **{name}**", reveal.image


_encoded: tuple[Image.Image, str] | None = None


def _data_uri(image: Image.Image) -> str:
    """*image* as a PNG data URI, the last one kept so that re-rendering the same reveal on every
    tick does not encode it again."""
    global _encoded
    if _encoded is not None and _encoded[0] is image:
        return _encoded[1]
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    uri = "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")
    _encoded = (image, uri)
    return uri


def reveal_html(reveal: Reveal | None) -> str:
    """The Game tab's reveal: the picture as a square the size of the canvas beside it, and the
    item's name under it. Nothing before the round is resolved."""
    if reveal is None:
        return ""
    name = html.escape(reveal.item, quote=True) if reveal.item else "?"
    picture = (
        f'<img src="{_data_uri(reveal.image)}" alt="{name}" '
        f'style="display:block;margin:0 auto;width:{GAME_REVEALED_SIZE};aspect-ratio:1;'
        'object-fit:contain;background:#fff;border:1px solid #ccc;border-radius:8px"/>'
        if reveal.image is not None
        else ""
    )
    return (
        f'<figure style="margin:0">{picture}'
        f'<figcaption style="text-align:center;font-size:1.6em;margin-top:0.4em">'
        f"It was: <strong>{name}</strong></figcaption></figure>"
    )


# Each side of the subtitles keeps this height, said or not, so the board never moves: two lines
# at the largest font. A longer text is drawn smaller, down to the smallest font, to fit in it.
SUBTITLE_FONT_PX = 20
SUBTITLE_MIN_FONT_PX = 9
SUBTITLE_LINE_HEIGHT = 1.4
SUBTITLE_HEIGHT_PX = round(2 * SUBTITLE_FONT_PX * SUBTITLE_LINE_HEIGHT)
# Who speaks in each zone, drawn on its top edge.
HOST_BADGE = "🤖"
PLAYERS_BADGE = "👤"
SUBTITLE_BADGE_PX = 22

# Run once by Gradio on the subtitles' element (`js_on_load`): fits each side's text in its box,
# now and whenever the text or the box's width changes. The server cannot do it: how many words a
# line holds depends on the window. The text starts at the largest font and shrinks, one pixel at
# a time, until it no longer overflows its box.
FIT_SUBTITLES_JS = f"""
if (!element.dataset.fitting) {{
  element.dataset.fitting = "1";
  const fit = () => {{
    for (const text of element.querySelectorAll("[data-fit]")) {{
      let size = {SUBTITLE_FONT_PX};
      text.style.fontSize = size + "px";
      while (size > {SUBTITLE_MIN_FONT_PX} && text.scrollHeight > text.clientHeight) {{
        size -= 1;
        text.style.fontSize = size + "px";
      }}
    }}
  }};
  new MutationObserver(fit).observe(element, {{childList: true, subtree: true, characterData: true}});
  new ResizeObserver(fit).observe(element);
  fit();
}}
"""


def subtitles_html(lines: LinesView, speech: SpeechView | None) -> str:
    """The subtitles under the Game board: the host's last line on the left under 🤖, the players'
    on the right under 👤 (what they are saying, the partial text in italics, or else what they last said). The
    whole row wide, the same height whether anything is said or not, however long the text: the
    page shrinks a long text's font until it fits (``FIT_SUBTITLES_JS``)."""
    partial = speech.partial_text.strip() if speech is not None else ""
    if partial:
        player = f"<em>{html.escape(partial, quote=False)}…</em>"
    elif lines.player:
        player = html.escape(lines.player, quote=False)
    else:
        player = ""
    host = html.escape(lines.host, quote=False)

    def side(text: str, align: str, who: str) -> str:
        shown = "background:rgba(255,255,255,0.08);border-radius:8px;" if text else ""
        # Who speaks here, as a badge on the zone's top edge: out of the text, so it takes none
        # of its room, and there before anything is said.
        badge = (
            f'<div style="position:absolute;top:-{SUBTITLE_BADGE_PX // 2}px;{align}:12px;'
            f'font-size:{SUBTITLE_BADGE_PX}px;line-height:1">{who}</div>'
        )
        # The inner box is what `FIT_SUBTITLES_JS` fits: a fixed height, and a font that starts at
        # the largest size. Without the script, a text too long is cut at the box.
        return (
            f'<div style="position:relative;flex:1;min-width:0;padding:14px 14px 8px;'
            f'text-align:{align};{shown}">{badge}'
            f'<div data-fit style="height:{SUBTITLE_HEIGHT_PX}px;overflow:hidden;'
            f'font-size:{SUBTITLE_FONT_PX}px">{text}</div></div>'
        )

    return (
        f'<div style="display:flex;gap:16px;margin-top:{SUBTITLE_BADGE_PX // 2}px;'
        f'line-height:{SUBTITLE_LINE_HEIGHT}">'
        f"{side(host, 'left', HOST_BADGE)}{side(player, 'right', PLAYERS_BADGE)}</div>"
    )


# The last seconds of a countdown show in red.
COUNTDOWN_URGENT_S = 5


def countdown_html(grace_left: int | None) -> str:
    """The seconds left to guess, as a badge in the Game canvas's top corner; nothing when no
    countdown runs."""
    if grace_left is None:
        return ""
    colour = "#d92d20" if grace_left <= COUNTDOWN_URGENT_S else "rgba(17,17,17,0.78)"
    return (
        f'<div style="margin:0 auto;width:{GAME_SIZE};display:flex;justify-content:flex-end;'
        'box-sizing:border-box">'
        f'<div style="position:relative;top:26px;right:16px;background:{colour};color:#fff;font-size:40px;font-weight:700;'
        'line-height:1;padding:10px 22px;border-radius:999px;font-variant-numeric:tabular-nums">'
        f"⏱ {grace_left}</div></div>"
    )


def speech_markdown(speech: SpeechView) -> str:
    """Speech recognition: whether it listens, the mic's health, what is being said."""
    if speech.mic_error:
        status = (
            f"⚠️ The microphone stopped: {html.escape(speech.mic_error, quote=False)}"
        )
    elif speech.muted:
        status = "🔇 Muted: the host hears nothing until you unmute"
    elif speech.running:
        status = "🟢 Listening"
    else:
        status = "⚪ Not listening"
    heard = (
        html.escape(speech.partial_text, quote=False) if speech.partial_text else "…"
    )
    return f"**Speech:** {status}\n\n_Hearing:_ {heard}"


def mute_label(speech: SpeechView) -> str:
    """The mute button's label: what a click does."""
    return "Unmute microphone" if speech.muted else "Mute microphone"


def body_markdown(body: BodyView) -> str:
    """The body's name and its status line."""
    status = body.view.status or "_No status._"
    return f"**{html.escape(body.name, quote=False)}**\n\n{status}"


@dataclass(frozen=True)
class Surfaces:
    """What every surface shows, rendered from one view. ``round_version`` stands for the canvas
    and the reveal: they change only when the round does."""

    banner: str = ""
    round: str = ""
    canvas: str = ""
    reveal_text: str = ""
    reveal_image: Image.Image | None = None
    speech: str = ""
    mute_label: str = ""
    game_canvas: str = ""
    game_reveal: str = ""
    game_subtitles: str = ""
    game_countdown: str = ""
    round_version: int = -1


def render(view: GameView) -> Surfaces:
    """Every surface's content for *view*."""
    current: RoundView = view.round
    reveal_text, reveal_image = reveal_view(current.reveal)
    return Surfaces(
        banner=banner_markdown(view.missing),
        round=round_markdown(current.category, current.phase, current.outcome),
        canvas=canvas_svg(current.segments),
        reveal_text=reveal_text,
        reveal_image=reveal_image,
        speech=speech_markdown(view.speech) if view.speech is not None else "",
        mute_label=mute_label(view.speech) if view.speech is not None else "",
        game_canvas=canvas_svg(
            current.segments,
            GAME_SIZE if current.reveal is None else GAME_REVEALED_SIZE,
        ),
        game_reveal=reveal_html(current.reveal),
        game_countdown=countdown_html(current.grace_left),
        game_subtitles=subtitles_html(view.lines, view.speech),
        round_version=current.version,
    )


# The order `changed` returns the surfaces in, which is the order of the timer's outputs.
SURFACE_FIELDS = (
    "banner",
    "round",
    "canvas",
    "reveal_text",
    "reveal_image",
    "speech",
    "mute_label",
    "game_canvas",
    "game_reveal",
    "game_subtitles",
    "game_countdown",
)
# The surfaces that change only with the round, compared by its version.
ROUND_SURFACES = ("canvas", "reveal_text", "reveal_image", "game_canvas", "game_reveal")

UNCHANGED = object()


def changed(new: Surfaces, old: Surfaces | None) -> list[Any]:
    """Each surface's new content, or ``UNCHANGED`` when it is the same as *old* — the canvas and
    the reveal by the round's version, the others by their text."""
    values: list[Any] = []
    for name in SURFACE_FIELDS:
        value = getattr(new, name)
        if old is None:
            values.append(value)
        elif name in ROUND_SURFACES:
            values.append(
                value if new.round_version != old.round_version else UNCHANGED
            )
        else:
            values.append(value if value != getattr(old, name) else UNCHANGED)
    return values


# --- The Blocks -----------------------------------------------------------------------------------


def build_page(controller: GameController) -> gr.Blocks:
    """The game's page over *controller* (specs/page.md, "The layout"): the banner above two tabs,
    Game open on load, Control the page for whoever runs the game."""
    first = render(controller.snapshot())

    with gr.Blocks(title=TITLE) as page:
        gr.HTML(PAGE_STYLE, padding=False)
        gr.Markdown(f"# {TITLE}")
        banner = gr.Markdown(first.banner, visible=bool(first.banner))

        with gr.Tabs(selected="game"):
            # Rendered on load, so the tab not open is up to date when it is opened.
            with gr.Tab("Game", id="game", render_children=True):
                # One line above the board: where the round is, and the controls.
                with gr.Row(equal_height=True):
                    game_round = gr.Markdown(first.round, min_width=320)
                    game_message = gr.Textbox(
                        placeholder="Type to the host: a category, a guess…",
                        show_label=False,
                        lines=1,
                        max_lines=1,
                        scale=2,
                        container=False,
                    )
                    game_send = gr.Button(
                        "Send", variant="primary", scale=0, min_width=90, size="md"
                    )
                    game_mute = gr.Button(
                        first.mute_label or "Mute microphone",
                        scale=0,
                        min_width=190,
                        size="md",
                        visible=controller.hears_speech,
                    )
                with gr.Row(equal_height=False):
                    with gr.Column(scale=1, elem_classes="game-board"):
                        game_canvas = gr.HTML(first.game_canvas)
                        # Laid over the canvas's top corner: each second redraws it alone.
                        game_countdown = gr.HTML(
                            first.game_countdown,
                            elem_classes="game-countdown",
                            padding=False,
                        )
                    # Hidden until the round is resolved: the canvas then takes the whole row.
                    with gr.Column(
                        scale=1, visible=bool(first.game_reveal)
                    ) as reveal_column:
                        game_reveal = gr.HTML(first.game_reveal)
                # Under the board: the host on the left, the players on the right.
                game_subtitles = gr.HTML(
                    first.game_subtitles, padding=False, js_on_load=FIT_SUBTITLES_JS
                )

            with gr.Tab("Control", id="control", render_children=True):
                with gr.Row(visible=controller.hears_speech):
                    speech = gr.Markdown(first.speech)
                    mute = gr.Button(first.mute_label or "Mute microphone", scale=0)

                with gr.Row(equal_height=False):
                    with gr.Column(scale=1):
                        round_line = gr.Markdown(first.round)
                        canvas = gr.HTML(first.canvas)
                        reveal_text = gr.Markdown(first.reveal_text)
                        reveal_image = gr.Image(
                            value=first.reveal_image,
                            type="pil",
                            label="What it was",
                            interactive=False,
                            height=REVEAL_HEIGHT,
                        )
                    with gr.Column(scale=1):
                        if controller.transcript is not None:
                            conversation_panel(
                                controller.transcript, height=CONVERSATION_HEIGHT
                            )
                        else:
                            gr.Markdown("_No host: the agent could not start._")
                        with gr.Row():
                            message = gr.Textbox(
                                placeholder="Type to the host: a category, a guess…",
                                show_label=False,
                                scale=5,
                            )
                            send = gr.Button("Send", variant="primary", scale=1)

                body_image: gr.Image | None = None
                body_status: gr.Markdown | None = None
                # A robot's view, whichever robot; the computer shows nothing of its own in v1 (no
                # camera without hand signs).
                if controller.body not in (None, "computer"):
                    with gr.Row(equal_height=False):
                        body_image = gr.Image(
                            type="numpy",
                            label="What the body sees",
                            interactive=False,
                            height=240,
                        )
                        body_status = gr.Markdown("")

                show_debug = gr.Checkbox(
                    label="Show debug panels (they show the secret)", value=False
                )
                with gr.Row(visible=False, equal_height=False) as debug_panels:
                    with gr.Column():
                        gr.Markdown("### World state")
                        if controller.world is not None:
                            world_state_panel(controller.world)
                    with gr.Column():
                        gr.Markdown("### Reactions")
                        if controller.reactions is not None:
                            reaction_panel(controller.reactions)

        last = gr.State(None)

        # Every widget showing each surface, in `SURFACE_FIELDS` order; the reveal's column follows
        # its content, shown only when there is something to reveal.
        shown_in: dict[str, list[tuple[Any, Any]]] = {
            "banner": [
                (banner, lambda value: gr.update(value=value, visible=bool(value)))
            ],
            "round": [(round_line, None), (game_round, None)],
            "canvas": [(canvas, None)],
            "reveal_text": [(reveal_text, None)],
            "reveal_image": [(reveal_image, None)],
            "speech": [(speech, None)],
            "mute_label": [(mute, None), (game_mute, None)],
            "game_canvas": [(game_canvas, None)],
            "game_subtitles": [(game_subtitles, None)],
            "game_countdown": [(game_countdown, None)],
            "game_reveal": [
                (game_reveal, None),
                (reveal_column, lambda value: gr.update(visible=bool(value))),
            ],
        }
        outputs = [widget for name in SURFACE_FIELDS for widget, _ in shown_in[name]]

        def on_send(text: str) -> str:
            controller.submit_utterance(text)
            return ""

        def on_mute() -> tuple[str, str, str]:
            heard = controller.snapshot().speech
            if heard is not None:
                controller.set_muted(not heard.muted)
            now = render(controller.snapshot())
            return now.mute_label, now.mute_label, now.speech

        def tick(previous: Surfaces | None) -> list[Any]:
            surfaces = render(controller.snapshot())
            updates: list[Any] = []
            for name, value in zip(
                SURFACE_FIELDS, changed(surfaces, previous), strict=True
            ):
                for _widget, convert in shown_in[name]:
                    if value is UNCHANGED:
                        updates.append(gr.skip())
                    else:
                        updates.append(convert(value) if convert else value)
            return [*updates, surfaces]

        # Gradio's dynamic event methods are not in its stubs, hence the narrow ignores.
        for box, button in ((message, send), (game_message, game_send)):
            button.click(on_send, inputs=box, outputs=box)  # pyright: ignore[reportAttributeAccessIssue]
            box.submit(on_send, inputs=box, outputs=box)  # pyright: ignore[reportAttributeAccessIssue]
        for button in (mute, game_mute):
            button.click(on_mute, outputs=[mute, game_mute, speech])  # pyright: ignore[reportAttributeAccessIssue]
        show_debug.change(  # pyright: ignore[reportAttributeAccessIssue]
            lambda show: gr.update(visible=show),
            inputs=show_debug,
            outputs=debug_panels,
        )
        gr.Timer(REFRESH_S).tick(  # pyright: ignore[reportAttributeAccessIssue]
            tick, inputs=last, outputs=[*outputs, last], show_progress="hidden"
        )

        if body_image is not None and body_status is not None:

            def tick_body() -> tuple[Any, str]:
                body = controller.body_view()
                if body is None:
                    return None, ""
                return body.view.frame, body_markdown(body)

            gr.Timer(REFRESH_S).tick(  # pyright: ignore[reportAttributeAccessIssue]
                tick_body, outputs=[body_image, body_status], show_progress="hidden"
            )
    return page
