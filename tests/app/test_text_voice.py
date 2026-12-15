"""The text voice (specs/persona.md, "The text voice"): the app's capability when no capability
gives the host a spoken voice."""

from __future__ import annotations

from wica.config import WicaConfig
from wica_interaction.session import Session

from pictionagent.app.text_voice import TEXT_VOICE, text_voice, text_voice_instructions


def test_its_section_says_the_lines_are_read() -> None:
    text = text_voice_instructions()

    assert "The players read you on their screen" in text
    # How the host addresses the players is WICA's primer's to teach, not the app's.
    assert "<say>" not in text
    assert "out loud" not in text


def test_added_to_a_session_it_is_the_host_s_voice_and_section() -> None:
    session = Session()
    try:
        assert session.init_agent(
            WicaConfig.from_dict(
                {
                    "agent": {
                        "provider": "fake",
                        "model": "scripted",
                        "model_kwargs": {"delay_s": 0, "script": [{"text": "<noop/>"}]},
                    }
                }
            )
        )
        assert session.output is None

        assert session.add(text_voice())

        assert session.output is not None
        assert session.wica is not None
        assert TEXT_VOICE in session.wica.prompt_sections
    finally:
        session.close()
