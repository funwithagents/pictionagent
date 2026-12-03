"""The page's render functions and its Blocks (specs/page.md)."""

from __future__ import annotations

import base64
import html
import io
import re
from typing import Any

import gradio as gr
import pytest
from PIL import Image
from wica_interaction.embodiment import EmbodimentView

from pictionagent.board import Reveal, RoundView
from pictionagent.capabilities import Capabilities
from pictionagent.controller import BodyView, GameController, GameView, SpeechView
from pictionagent.conversation import LinesView
from pictionagent.drawer import Point, segments_of
from pictionagent.page import (
    FIT_SUBTITLES_JS,
    GAME_REVEALED_SIZE,
    GAME_SIZE,
    SURFACE_FIELDS,
    UNCHANGED,
    banner_markdown,
    body_markdown,
    build_page,
    canvas_svg,
    changed,
    countdown_html,
    mute_label,
    render,
    reveal_html,
    reveal_view,
    round_markdown,
    speech_markdown,
    subtitles_html,
)
from pictionagent.world import GamePhase, RoundOutcome
from tests.support import SQUARE


def view(**round_fields: Any) -> GameView:
    return GameView(
        running=True,
        missing=(),
        capabilities=Capabilities(),
        round=RoundView(**round_fields),
        speech=None,
    )


# --- Render functions -----------------------------------------------------------------------------


def test_an_empty_canvas_has_no_line() -> None:
    svg = canvas_svg(())

    assert svg.startswith("<svg")
    assert "<line" not in svg


def test_the_canvas_draws_each_segment_where_it_is() -> None:
    svg = canvas_svg(segments_of(SQUARE))

    lines = re.findall(
        r'<line x1="([\d.]+)" y1="([\d.]+)" x2="([\d.]+)" y2="([\d.]+)"/>', svg
    )
    assert [tuple(float(v) for v in line) for line in lines] == [
        (a.x, a.y, b.x, b.y) for a, b in segments_of(SQUARE)
    ]
    assert 'viewBox="0 0 512 512"' in svg


@pytest.mark.parametrize(
    ("phase", "outcome", "words"),
    [
        (GamePhase.IDLE, None, "Choose a category"),
        (GamePhase.DRAWING, None, "guess what it is"),
        (GamePhase.GRACE, None, "last chance"),
        (GamePhase.RESOLVED, RoundOutcome.GUESSED, "guessed"),
        (GamePhase.RESOLVED, RoundOutcome.REVEALED, "time ran out"),
        (GamePhase.RESOLVED, RoundOutcome.CANCELLED, "stopped"),
    ],
)
def test_the_round_in_plain_words(
    phase: GamePhase, outcome: RoundOutcome | None, words: str
) -> None:
    assert words in round_markdown("Animals", phase, outcome)
    assert "Animals" in round_markdown("Animals", phase, outcome)


def test_no_category_is_said() -> None:
    assert "No category yet" in round_markdown(None, GamePhase.IDLE, None)


def test_nothing_is_revealed_without_a_reveal() -> None:
    assert reveal_view(None) == ("", None)


def test_the_reveal_names_the_item_and_shows_its_picture() -> None:
    image = Image.new("RGB", (4, 4))

    text, shown = reveal_view(Reveal(item="giraffe", image=image))

    assert "giraffe" in text
    assert shown is image


def test_the_canvas_is_capped_at_its_size() -> None:
    assert "width:300px" in canvas_svg(())
    assert f"width:{GAME_SIZE}" in canvas_svg((), GAME_SIZE)


def test_the_game_tab_reveals_nothing_before_the_round_is_over() -> None:
    assert reveal_html(None) == ""
    assert render(view(category="Animals")).game_reveal == ""


def test_the_game_tab_reveal_inlines_the_picture_and_names_the_item() -> None:
    image = Image.new("RGB", (4, 4), "red")

    shown = reveal_html(Reveal(item="<giraffe>", image=image))

    match = re.search(r'src="data:image/png;base64,([^"]+)"', shown)
    assert match is not None
    assert Image.open(io.BytesIO(base64.b64decode(match.group(1)))).getpixel(
        (0, 0)
    ) == (255, 0, 0)
    assert "&lt;giraffe&gt;" in shown
    assert f"width:{GAME_REVEALED_SIZE}" in shown


def test_a_reveal_without_a_picture_still_names_the_item() -> None:
    shown = reveal_html(Reveal(item="giraffe", image=None))

    assert "giraffe" in shown
    assert "<img" not in shown


def texts(band: str) -> list[str]:
    """What each zone of the subtitles holds as its text, the host's then the players'."""
    return re.findall(r"<div data-fit[^>]*>(.*?)</div>", band)


def test_the_subtitles_keep_their_room_before_anyone_speaks() -> None:
    empty = subtitles_html(LinesView(), SpeechView(True, None, ""))

    # Each zone is named before anything is said in it.
    assert empty.count("🤖") == 1 and empty.count("👤") == 1
    # Two empty sides of the same height as full ones: the board never moves.
    assert empty.count("height:56px") == 2


def test_a_long_line_is_whole_in_a_box_the_page_fits_it_to() -> None:
    long_line = "Monuments it is! " + "Watch the board and shout out your guesses. " * 6
    band = subtitles_html(LinesView(host=long_line), None)

    # Nothing of the text is cut by the server, and no line clamp hides its end.
    assert html.escape(long_line, quote=False) in band
    assert "line-clamp" not in band
    # Each side is a box of the same height as a short line's, marked for the page's script,
    # which shrinks the font until the text fits.
    assert band.count("data-fit") == 2
    assert band.count("height:56px") == 2
    assert 'querySelectorAll("[data-fit]")' in FIT_SUBTITLES_JS
    assert "scrollHeight > text.clientHeight" in FIT_SUBTITLES_JS


def test_the_host_is_on_the_left_and_the_players_on_the_right() -> None:
    band = subtitles_html(LinesView(player="is it a <cat>?", host="Not quite!"), None)

    assert band.index("🤖") < band.index("Not quite!") < band.index("👤")
    assert band.index("👤") < band.index("is it a &lt;cat&gt;?")
    # The emoji name the zones from their top edge: they are not part of the lines.
    assert texts(band) == ["Not quite!", "is it a &lt;cat&gt;?"]
    assert "text-align:right" in band[band.index("Not quite!") :]


def test_what_is_being_said_comes_ahead_of_the_last_line() -> None:
    band = subtitles_html(
        LinesView(player="is it a cat?", host=""), SpeechView(True, None, "a gira")
    )

    assert "<em>a gira…</em>" in band
    assert "is it a cat?" not in band
    assert texts(band)[0] == ""  # the host has said nothing yet


def test_no_countdown_without_a_running_clock() -> None:
    assert countdown_html(None) == ""
    assert render(view(phase=GamePhase.DRAWING)).game_countdown == ""


def test_the_countdown_shows_the_seconds_left_in_red_at_the_end() -> None:
    calm = countdown_html(12)
    urgent = countdown_html(3)

    assert "⏱ 12" in calm and "#d92d20" not in calm
    assert "⏱ 3" in urgent and "#d92d20" in urgent
    assert f"width:{GAME_SIZE}" in calm


def test_each_second_sends_the_countdown_and_not_the_canvas() -> None:
    before = render(view(phase=GamePhase.GRACE, version=7, grace_left=12))
    after = render(view(phase=GamePhase.GRACE, version=7, grace_left=11))

    values = dict(zip(SURFACE_FIELDS, changed(after, before), strict=True))

    assert "⏱ 11" in values["game_countdown"]
    assert values["game_canvas"] is UNCHANGED
    assert values["round"] is UNCHANGED


def test_the_banner_lists_each_line_escaped() -> None:
    assert banner_markdown(()) == ""

    banner = banner_markdown(["Agent: <no key>", "Drawing: token unset"])

    assert "&lt;no key&gt;" in banner
    assert "Drawing: token unset" in banner


def test_speech_says_whether_it_listens_and_what_it_hears() -> None:
    assert "Listening" in speech_markdown(SpeechView(True, None, "is it a"))
    assert "is it a" in speech_markdown(SpeechView(True, None, "is it a"))
    assert "Not listening" in speech_markdown(SpeechView(False, None, ""))
    dead = speech_markdown(SpeechView(True, "device lost", ""))
    assert "microphone stopped" in dead and "device lost" in dead


def test_a_muted_microphone_is_said_and_the_button_offers_to_unmute() -> None:
    muted = SpeechView(True, None, "", muted=True)
    listening = SpeechView(True, None, "")

    assert "Muted" in speech_markdown(muted)
    assert "Listening" not in speech_markdown(muted)
    assert mute_label(muted) == "Unmute microphone"
    assert mute_label(listening) == "Mute microphone"


def test_a_stopped_microphone_is_reported_ahead_of_the_mute() -> None:
    dead = speech_markdown(SpeechView(True, "device lost", "", muted=True))

    assert "microphone stopped" in dead
    assert "Muted" not in dead


def test_the_body_shows_its_status() -> None:
    text = body_markdown(
        BodyView(name="Reachy Mini", view=EmbodimentView(status="2 people"))
    )

    assert "Reachy Mini" in text and "2 people" in text


# --- What a tick sends ----------------------------------------------------------------------------


def test_the_first_tick_sends_everything() -> None:
    assert UNCHANGED not in changed(render(view()), None)


def test_an_unchanged_view_sends_nothing() -> None:
    surfaces = render(view(category="Animals", version=3))

    assert changed(render(view(category="Animals", version=3)), surfaces) == [
        UNCHANGED
    ] * len(SURFACE_FIELDS)


def test_a_new_segment_sends_the_canvas() -> None:
    before = render(view(version=1))
    after = render(view(segments=((Point(0, 0), Point(1, 1)),), version=2))

    values = dict(zip(SURFACE_FIELDS, changed(after, before), strict=True))

    assert values["canvas"] is not UNCHANGED
    assert "<line" in values["canvas"]
    assert "<line" in values["game_canvas"]
    assert values["banner"] is UNCHANGED


def test_the_end_of_the_round_sends_the_game_tab_reveal() -> None:
    before = render(view(phase=GamePhase.GRACE, version=4))
    after = render(
        view(
            phase=GamePhase.RESOLVED,
            outcome=RoundOutcome.REVEALED,
            reveal=Reveal(item="giraffe", image=Image.new("RGB", (4, 4))),
            version=5,
        )
    )

    values = dict(zip(SURFACE_FIELDS, changed(after, before), strict=True))

    assert "giraffe" in values["game_reveal"]
    assert "time ran out" in values["round"]
    # Beside the reveal the canvas shrinks to its size, room left for the item's name.
    assert f"width:{GAME_REVEALED_SIZE}" in values["game_canvas"]


def test_muting_sends_the_button_and_the_speech_status_only() -> None:
    def hearing(muted: bool) -> GameView:
        return GameView(
            running=True,
            missing=(),
            capabilities=Capabilities(hears_speech=True),
            round=RoundView(),
            speech=SpeechView(True, None, "", muted=muted),
        )

    values = dict(
        zip(
            SURFACE_FIELDS,
            changed(render(hearing(True)), render(hearing(False))),
            strict=True,
        )
    )

    assert values["mute_label"] == "Unmute microphone"
    assert "Muted" in values["speech"]
    assert values["canvas"] is UNCHANGED
    assert values["banner"] is UNCHANGED


def test_a_new_partial_sends_the_subtitles_and_not_the_canvas() -> None:
    def hearing(partial: str) -> GameView:
        return GameView(
            running=True,
            missing=(),
            capabilities=Capabilities(hears_speech=True),
            round=RoundView(segments=((Point(0, 0), Point(1, 1)),), version=2),
            speech=SpeechView(True, None, partial),
            lines=LinesView(host="Go!"),
        )

    values = dict(
        zip(
            SURFACE_FIELDS,
            changed(render(hearing("is it")), render(hearing("is"))),
            strict=True,
        )
    )

    assert "is it…" in values["game_subtitles"]
    assert values["game_canvas"] is UNCHANGED
    assert values["canvas"] is UNCHANGED


def test_a_banner_line_is_sent_when_it_appears() -> None:
    before = render(view())
    after = render(
        GameView(
            running=True,
            missing=("Agent: no key",),
            capabilities=Capabilities(),
            round=RoundView(),
            speech=None,
        )
    )

    values = dict(zip(SURFACE_FIELDS, changed(after, before), strict=True))

    assert "Agent: no key" in values["banner"]


# --- The Blocks -----------------------------------------------------------------------------------


@pytest.mark.parametrize("hears", [False, True])
def test_the_page_builds_over_a_degraded_controller(hears: bool) -> None:
    controller = GameController.degraded("config file 'x.json': bad")
    controller.capabilities = Capabilities(hears_speech=hears)

    page = build_page(controller)

    assert isinstance(page, gr.Blocks)
    markdown = [
        block.value for block in page.blocks.values() if isinstance(block, gr.Markdown)
    ]
    assert any("config file 'x.json': bad" in str(value) for value in markdown)


def test_the_body_panel_is_drawn_only_with_a_body() -> None:
    controller = GameController.degraded("no session")
    without = build_page(controller)
    controller.capabilities = Capabilities(body="reachy", speaks_aloud=True)
    with_body = build_page(controller)

    def images(page: gr.Blocks) -> int:
        return sum(isinstance(block, gr.Image) for block in page.blocks.values())

    # The reveal's picture is always there; the body adds its camera.
    assert images(with_body) == images(without) + 1


def test_the_page_opens_on_the_game_tab_with_the_control_tab_beside_it() -> None:
    page = build_page(GameController.degraded("no session"))

    tabs = [block for block in page.blocks.values() if isinstance(block, gr.Tab)]
    assert [tab.label for tab in tabs] == ["Game", "Control"]
    (switcher,) = [b for b in page.blocks.values() if isinstance(b, gr.Tabs)]
    assert switcher.selected == "game"
    canvases = [
        block.value
        for block in page.blocks.values()
        if isinstance(block, gr.HTML) and str(block.value).startswith("<svg")
    ]
    assert any(f"width:{GAME_SIZE}" in str(svg) for svg in canvases)
    assert any("width:300px" in str(svg) for svg in canvases)
