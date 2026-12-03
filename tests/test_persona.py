"""The persona assembled per session (specs/persona.md), and the game rules it teaches
(specs/game.md, "What the game-rules fragment says")."""

from __future__ import annotations

import itertools
import re
from pathlib import Path

import pytest
from wica import World

from pictionagent import world as w
from pictionagent.capabilities import Body, Capabilities
from pictionagent.commands import build_commands
from pictionagent.drawer import Drawer
from pictionagent.persona import assemble_persona, fragment
from tests.support import fixed_generate

CHARACTER = "# Who you are\n\nYou are a cheerful test host.\n"
REPO = Path(__file__).resolve().parent.parent

# A distinctive line from each fragment, to tell which ones a prompt holds.
MARKERS = {
    "game_rules": "## How the game runs",
    "speaking_aloud": "Your voice speaks it out loud",
    "speaking_text": "The players read you on their screen",
    "hearing_speech": "written down by speech recognition",
    "hearing_typed": "The players type to you",
    "reachy": "You are a Reachy Mini",
}

ROBOT_COMMANDS = (
    "play_emotion",
    "celebrate",
    "set_motors_state",
    "get_motors_state",
    "start_tracking",
)


def fragments_in(prompt: str) -> set[str]:
    return {name for name, marker in MARKERS.items() if marker in prompt}


def every_capability_set() -> list[Capabilities]:
    bodies: tuple[Body, ...] = ("none", "computer", "reachy")
    sets = []
    for body, hears, acts, perceives in itertools.product(
        bodies, (False, True), (False, True), (False, True)
    ):
        if body == "none" and (acts or perceives):
            continue
        sets.append(
            Capabilities(
                body=body,
                speaks_aloud=body != "none",
                hears_speech=hears,
                acts=acts,
                perceives=perceives,
            )
        )
    return sets


# --- Which parts, in which order ------------------------------------------------------------------


@pytest.mark.parametrize("caps", every_capability_set(), ids=repr)
def test_each_session_gets_exactly_its_fragments(caps: Capabilities) -> None:
    prompt = assemble_persona(CHARACTER, caps, grace_seconds=10)

    expected = {
        "game_rules",
        "speaking_aloud" if caps.speaks_aloud else "speaking_text",
        "hearing_speech" if caps.hears_speech else "hearing_typed",
    }
    if caps.body == "reachy":
        expected.add("reachy")
    assert fragments_in(prompt) == expected


@pytest.mark.parametrize("caps", every_capability_set(), ids=repr)
def test_no_placeholder_or_marker_is_left(caps: Capabilities) -> None:
    prompt = assemble_persona(
        CHARACTER, caps, grace_seconds=7, body_addendum="\n\n## Extra"
    )

    assert "{" not in prompt
    assert "<!--" not in prompt
    assert "\n\n\n" not in prompt


def test_the_parts_come_in_order_with_the_character_first() -> None:
    caps = Capabilities(body="reachy", speaks_aloud=True, hears_speech=True, acts=True)
    addendum = "\n\n## Your emotions\n\nThe emotions you can play: happy, sad."

    prompt = assemble_persona(CHARACTER, caps, grace_seconds=10, body_addendum=addendum)

    assert prompt.startswith(CHARACTER.strip())
    positions = [
        prompt.index(MARKERS["game_rules"]),
        prompt.index(MARKERS["speaking_aloud"]),
        prompt.index(MARKERS["hearing_speech"]),
        prompt.index(MARKERS["reachy"]),
        prompt.index("## Your emotions"),
    ]
    assert positions == sorted(positions)
    assert prompt.rstrip().endswith("happy, sad.")


def test_the_grace_duration_is_the_configured_one() -> None:
    prompt = assemble_persona(CHARACTER, Capabilities(), grace_seconds=7)

    assert "start_grace_period(7)" in prompt
    assert "7 seconds left" in prompt


def test_an_empty_addendum_adds_nothing() -> None:
    caps = Capabilities(body="computer", speaks_aloud=True)

    assert assemble_persona(CHARACTER, caps, grace_seconds=10, body_addendum="  ") == (
        assemble_persona(CHARACTER, caps, grace_seconds=10)
    )


# --- The robot's paragraphs -----------------------------------------------------------------------


def test_a_robot_that_does_not_act_is_told_of_no_robot_command() -> None:
    caps = Capabilities(body="reachy", speaks_aloud=True, acts=False, perceives=False)

    prompt = assemble_persona(CHARACTER, caps, grace_seconds=10)

    assert MARKERS["reachy"] in prompt
    assert not any(name in prompt for name in ROBOT_COMMANDS)


def test_a_robot_that_acts_is_told_how_to_move() -> None:
    caps = Capabilities(body="reachy", speaks_aloud=True, acts=True)

    prompt = assemble_persona(CHARACTER, caps, grace_seconds=10)

    assert "`play_emotion`" in prompt
    assert "never speak and play an emotion in the same turn" in prompt


def test_a_robot_that_acts_celebrates_every_right_guess() -> None:
    acting = assemble_persona(
        CHARACTER,
        Capabilities(body="reachy", speaks_aloud=True, acts=True),
        grace_seconds=10,
    )
    still = assemble_persona(
        CHARACTER,
        Capabilities(body="reachy", speaks_aloud=True, acts=False),
        grace_seconds=10,
    )

    assert "Celebrate every right guess" in acting
    assert "you always call `celebrate`, before you say a word about it" in acting
    assert "stop what is running and call `celebrate`, without a word" in acting
    assert "once it has completed: say the guess is right" in acting
    assert "Never answer an ordinary wrong guess with one" in acting
    assert "Celebrate every right guess" not in still


def test_a_robot_that_does_not_perceive_is_told_of_no_players_in_view() -> None:
    blind = assemble_persona(
        CHARACTER,
        Capabilities(body="reachy", speaks_aloud=True, acts=True, perceives=False),
        grace_seconds=10,
    )
    seeing = assemble_persona(
        CHARACTER,
        Capabilities(body="reachy", speaks_aloud=True, acts=True, perceives=True),
        grace_seconds=10,
    )

    assert "camera" not in blind
    assert "The people around you" not in blind
    assert "A camera in your head sees the faces" in seeing


def test_no_fragment_mentions_a_setup_the_session_is_not_in() -> None:
    for name in MARKERS:
        text = fragment(name).lower()
        assert "if you have a" not in text, name
        assert "if you are a robot" not in text, name


# --- The game rules match the code ----------------------------------------------------------------

# Commands available as tools but outside the round's flow, so the rules need not teach them.
NOT_TAUGHT = {"clear_drawing"}


def game_command_names() -> set[str]:
    world = World.__new__(World)  # never started: build_commands only closes over it
    return {
        fn.__name__ for fn in build_commands(world, Drawer(), generate=fixed_generate)
    }


def code_spans(text: str) -> set[str]:
    """The identifiers the text quotes as code: `name` and `name(...)`."""
    return {match.group(1) for match in re.finditer(r"`([a-z_]+)(?:\([^`]*\))?`", text)}


def test_every_name_the_rules_quote_exists_in_the_code() -> None:
    entries = {
        value
        for name, value in vars(w).items()
        if name.isupper() and isinstance(value, str)
    }

    quoted = code_spans(fragment("game_rules"))

    assert quoted <= game_command_names() | entries, (
        quoted - game_command_names() - entries
    )


def test_every_command_of_the_round_is_taught() -> None:
    quoted = code_spans(fragment("game_rules"))

    assert game_command_names() - NOT_TAUGHT <= quoted


def test_the_rules_ask_for_a_line_with_every_move() -> None:
    rules = fragment("game_rules")

    assert "every move you make comes with a short line in the same response" in rules
    assert "that the drawing is coming" in rules
    assert "answer the players at once" in rules
    assert "do not pick your item yet" in rules
    assert "when the countdown starts" in rules


def test_the_countdown_is_announced_with_its_length() -> None:
    prompt = assemble_persona(CHARACTER, Capabilities(), grace_seconds=20)

    assert "start_grace_period(20)` and, in the same response, announce it" in prompt
    assert "20 seconds left to guess" in prompt


def test_a_host_that_speaks_aloud_lets_itself_finish() -> None:
    aloud = assemble_persona(
        CHARACTER, Capabilities(body="computer", speaks_aloud=True), grace_seconds=10
    )
    written = assemble_persona(CHARACTER, Capabilities(), grace_seconds=10)

    assert "While your `say` is still running, say nothing new" in aloud
    assert "end that same response with a `<next>` note" in aloud
    assert "Cut yourself off only on purpose" in aloud
    # Written lines are delivered at once: there is nothing to wait for.
    assert "Let yourself finish" not in written


def test_no_game_starts_before_a_player_asks() -> None:
    rules = fragment("game_rules")

    assert "none starts until a player asks for one" in rules
    assert "then simply chat" in rules
    assert "Do not list the categories or push the game again" in rules
    assert "once a round is on, you drive it" in rules


def test_the_rules_keep_the_secret_out_of_every_word() -> None:
    rules = fragment("game_rules")

    assert "never write it anywhere in your response" in rules
    assert "private thoughts" in rules
    assert "goes into `draw_item`, and nowhere else" in rules


def test_the_default_character_says_nothing_about_rules_or_commands() -> None:
    character = (REPO / "prompts" / "host.md").read_text(encoding="utf-8")

    assert character.startswith("# Who you are")
    assert not code_spans(character)
    assert "<say>" not in character
