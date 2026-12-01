"""The concept-to-points generator (specs/drawing.md, "The generator"). Only the image call is
faked: the contour extraction and the resampling run for real."""

from __future__ import annotations

import math

import pytest
from PIL import Image, ImageDraw

from pictionagent import drawing_generator
from pictionagent.drawing_generator import (
    MAX_GENERATION_ATTEMPTS,
    generate_points,
)


def circle_image(radius: int = 150) -> Image.Image:
    """A black circle outline on white, centred in the 512x512 space."""
    image = Image.new("RGB", (512, 512), "white")
    ImageDraw.Draw(image).ellipse(
        (256 - radius, 256 - radius, 256 + radius, 256 + radius),
        outline="black",
        width=6,
    )
    return image


def blank_image() -> Image.Image:
    return Image.new("RGB", (512, 512), "white")


def fake_images(
    monkeypatch: pytest.MonkeyPatch, images: list[Image.Image]
) -> list[tuple[str, str | None]]:
    """Replace the network call with *images*, in order; return the calls it received."""
    calls: list[tuple[str, str | None]] = []
    queue = list(images)

    def generate_image(concept: str, hf_token: str | None) -> Image.Image:
        calls.append((concept, hf_token))
        return queue.pop(0)

    monkeypatch.setattr(drawing_generator, "_generate_image", generate_image)
    return calls


def test_a_concept_becomes_points_on_its_outline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    image = circle_image(radius=150)
    fake_images(monkeypatch, [image])

    drawing = generate_points("a wheel", hf_token="t", n_points=40)

    assert len(drawing.points) == 40
    assert drawing.image is image
    # Every point lies on the circle's outer edge, within the stroke's width.
    for x, y in drawing.points:
        assert 0 <= x < 512 and 0 <= y < 512
        assert math.hypot(x - 256, y - 256) == pytest.approx(153, abs=5)


def test_points_are_evenly_spaced_along_the_outline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_images(monkeypatch, [circle_image()])

    points = generate_points("a wheel", hf_token=None, n_points=24).points

    gaps = [
        math.dist(points[i], points[(i + 1) % len(points)]) for i in range(len(points))
    ]
    assert max(gaps) - min(gaps) < 0.15 * (sum(gaps) / len(gaps))


def test_a_blank_image_is_generated_again(monkeypatch: pytest.MonkeyPatch) -> None:
    good = circle_image()
    calls = fake_images(monkeypatch, [blank_image(), blank_image(), good])

    drawing = generate_points("a wheel", hf_token="t")

    assert len(calls) == 3
    assert drawing.image is good


def test_every_image_blank_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = fake_images(monkeypatch, [blank_image()] * MAX_GENERATION_ATTEMPTS)

    with pytest.raises(ValueError, match="no traceable outline"):
        generate_points("nothing", hf_token="t")
    assert len(calls) == MAX_GENERATION_ATTEMPTS


def test_the_concept_and_token_reach_the_image_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = fake_images(monkeypatch, [circle_image()])

    generate_points("a giraffe", hf_token="secret-token")

    assert calls == [("a giraffe", "secret-token")]


def test_the_token_is_never_read_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PICTIONAGENT_HF_TOKEN", "from-the-environment")
    calls = fake_images(monkeypatch, [circle_image()])

    generate_points("a giraffe", hf_token=None)

    assert calls == [("a giraffe", None)]
