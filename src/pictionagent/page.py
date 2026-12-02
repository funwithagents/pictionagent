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

import html
from dataclasses import dataclass
from typing import Any

import gradio as gr
from PIL import Image
from wica.contrib.gradio import conversation_panel, reaction_panel, world_state_panel

from pictionagent.board import Reveal, RoundView
from pictionagent.controller import BodyView, GameController, GameView, SpeechView
from pictionagent.drawer import Segment
from pictionagent.world import GamePhase, RoundOutcome

TITLE = "Pictionagent"
REFRESH_S = 0.2
CANVAS_SIZE = 512
CONVERSATION_HEIGHT = 520
# On screen the canvas and the reveal's picture stack in one column no taller than the conversation.
CANVAS_DISPLAY_PX = 300
REVEAL_HEIGHT = 180

# --- Render functions -----------------------------------------------------------------------------


def banner_markdown(missing: tuple[str, ...] | list[str]) -> str:
    """The banner listing what could not start, or nothing."""
    if not missing:
        return ""
    lines = "\n".join(f"> - {html.escape(line, quote=False)}" for line in missing)
    return (
        f"> ⚠️ **Some parts could not start.** The game runs with what could.\n{lines}"
    )


def canvas_svg(segments: tuple[Segment, ...] | list[Segment]) -> str:
    """The drawing as inline SVG in the generator's 512x512 space, scaled to its column."""
    lines = "".join(
        f'<line x1="{a.x:.1f}" y1="{a.y:.1f}" x2="{b.x:.1f}" y2="{b.y:.1f}"/>'
        for a, b in segments
    )
    return (
        f'<svg viewBox="0 0 {CANVAS_SIZE} {CANVAS_SIZE}" xmlns="http://www.w3.org/2000/svg" '
        f'style="width:100%;max-width:{CANVAS_DISPLAY_PX}px;aspect-ratio:1;background:#fff;'
        'border:1px solid #ccc;border-radius:8px">'
        '<g stroke="#111" stroke-width="4" stroke-linecap="round" fill="none">'
        f"{lines}</g></svg>"
    )


_PHASE_WORDS: dict[GamePhase, str] = {
    GamePhase.IDLE: "Say hello to start a game.",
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
    return f"{chosen} · {where}"


def reveal_view(reveal: Reveal | None) -> tuple[str, Image.Image | None]:
    """The end of the round: the item's name and the picture the drawing was traced from."""
    if reveal is None:
        return "", None
    name = html.escape(reveal.item, quote=False) if reveal.item else "?"
    return f"### It was: **{name}**", reveal.image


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
)

UNCHANGED = object()


def changed(new: Surfaces, old: Surfaces | None) -> list[Any]:
    """Each surface's new content, or ``UNCHANGED`` when it is the same as *old* — the canvas and
    the reveal by the round's version, the others by their text."""
    values: list[Any] = []
    for name in SURFACE_FIELDS:
        value = getattr(new, name)
        if old is None:
            values.append(value)
        elif name in ("canvas", "reveal_text", "reveal_image"):
            values.append(
                value if new.round_version != old.round_version else UNCHANGED
            )
        else:
            values.append(value if value != getattr(old, name) else UNCHANGED)
    return values


# --- The Blocks -----------------------------------------------------------------------------------


def _skip(values: list[Any]) -> list[Any]:
    return [gr.skip() if value is UNCHANGED else value for value in values]


def build_page(controller: GameController) -> gr.Blocks:
    """The game's page over *controller* (specs/page.md, "The layout")."""
    caps = controller.capabilities
    first = render(controller.snapshot())

    with gr.Blocks(title=TITLE) as page:
        gr.Markdown(f"# {TITLE}")
        banner = gr.Markdown(first.banner)

        # The mute is at the top, in reach whatever the page is scrolled to.
        with gr.Row(visible=caps.hears_speech):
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
        # The robot's view; the computer shows nothing of its own in v1 (no camera without hand signs).
        if caps.body == "reachy":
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

        def on_send(text: str) -> str:
            controller.submit_utterance(text)
            return ""

        def on_mute() -> tuple[str, str]:
            heard = controller.snapshot().speech
            if heard is not None:
                controller.set_muted(not heard.muted)
            now = render(controller.snapshot())
            return now.mute_label, now.speech

        def tick(previous: Surfaces | None) -> list[Any]:
            surfaces = render(controller.snapshot())
            return [*_skip(changed(surfaces, previous)), surfaces]

        outputs = [
            banner,
            round_line,
            canvas,
            reveal_text,
            reveal_image,
            speech,
            mute,
            last,
        ]
        # Gradio's dynamic event methods are not in its stubs, hence the narrow ignores.
        send.click(on_send, inputs=message, outputs=message)  # pyright: ignore[reportAttributeAccessIssue]
        message.submit(on_send, inputs=message, outputs=message)  # pyright: ignore[reportAttributeAccessIssue]
        mute.click(on_mute, outputs=[mute, speech])  # pyright: ignore[reportAttributeAccessIssue]
        show_debug.change(  # pyright: ignore[reportAttributeAccessIssue]
            lambda show: gr.update(visible=show),
            inputs=show_debug,
            outputs=debug_panels,
        )
        gr.Timer(REFRESH_S).tick(  # pyright: ignore[reportAttributeAccessIssue]
            tick, inputs=last, outputs=outputs, show_progress="hidden"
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
