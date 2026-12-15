"""The real drawing generator, once (specs/e2e.md, "The drawing"): a concept through Hugging Face
Inference to points and an image, then played on a `Drawer`. Skips without the token."""

from __future__ import annotations

import asyncio

from PIL import Image
from support import require_env

from pictionagent.capabilities.game.drawer import Drawer, Segment
from pictionagent.capabilities.game.drawing_generator import generate_points

TOKEN_ENV = "PICTIONAGENT_HF_TOKEN"


def test_a_concept_becomes_a_drawing_and_plays() -> None:
    token = require_env(TOKEN_ENV)

    drawing = generate_points("a house", hf_token=token, n_points=30)

    assert len(drawing.points) == 30
    assert all(0 <= x <= 512 and 0 <= y <= 512 for x, y in drawing.points)
    assert isinstance(drawing.image, Image.Image)
    assert drawing.image.size == (512, 512)

    drawer = Drawer(delay_ms=0)
    drawn: list[Segment] = []
    drawer.segment_drawn.subscribe(drawn.append)

    assert asyncio.run(drawer.start_drawing(drawing.points)) == "Drew all 30 segments."
    assert len(drawn) == 30
