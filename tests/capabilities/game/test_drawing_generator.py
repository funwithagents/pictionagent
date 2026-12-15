"""The concept-to-points generator (specs/drawing.md, "The generator"). Only the image call is
faked: the outline extraction and the resampling run for real."""

from __future__ import annotations

import math
import threading
from collections.abc import Sequence

import pytest
from huggingface_hub.errors import InferenceTimeoutError
from PIL import Image, ImageDraw

from pictionagent.capabilities.game import drawing_generator
from pictionagent.capabilities.game.drawing_generator import (
    MAX_GENERATION_ATTEMPTS,
    extract_outline,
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
    monkeypatch: pytest.MonkeyPatch, images: Sequence[Image.Image | Exception]
) -> list[tuple[str, str | None]]:
    """Replace the network call with *images*, in order (an exception is raised); return the
    calls it received."""
    calls: list[tuple[str, str | None]] = []
    queue = list(images)

    def generate_image(concept: str, hf_token: str | None) -> Image.Image:
        calls.append((concept, hf_token))
        image = queue.pop(0)
        if isinstance(image, Exception):
            raise image
        return image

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

    with pytest.raises(ValueError, match="no traceable drawing after 5"):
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


# --- The outline is the whole subject's ------------------------------------------------------------


def bounds(image: Image.Image) -> tuple[float, float, float, float]:
    """The bounding box of the outline traced from *image*: left, top, right, bottom."""
    outline = extract_outline(image)
    xs, ys = [p.x for p in outline], [p.y for p in outline]
    return min(xs), min(ys), max(xs), max(ys)


def test_a_gap_in_the_line_does_not_reduce_the_outline_to_the_line() -> None:
    image = Image.new("RGB", (512, 512), "white")
    # A circle left open over 3 degrees: the background reaches inside through the gap.
    ImageDraw.Draw(image).arc((106, 106, 406, 406), 3, 360, fill="black", width=6)

    outline = extract_outline(image)

    # Traced around the open line, the outline would also run along its inner edge, at 144.
    for x, y in outline:
        assert math.hypot(x - 256, y - 256) > 147


def test_a_pale_line_is_traced() -> None:
    image = Image.new("RGB", (512, 512), "white")
    ImageDraw.Draw(image).ellipse(
        (106, 106, 406, 406), outline=(170, 170, 170), width=4
    )

    assert bounds(image) == pytest.approx((106, 106, 406, 406), abs=3)


def test_an_inner_shape_larger_than_any_line_is_not_the_outline() -> None:
    image = Image.new("RGB", (512, 512), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((60, 60, 450, 450), outline="black", width=4)
    draw.rectangle(
        (200, 200, 330, 330), fill="orange"
    )  # the largest filled area of the image

    assert bounds(image) == pytest.approx((60, 60, 450, 450), abs=3)


def test_parts_drawn_apart_are_traced_as_one_subject() -> None:
    image = Image.new("RGB", (512, 512), "white")
    draw = ImageDraw.Draw(image)
    draw.ellipse((100, 200, 220, 320), fill="red", outline="black", width=5)
    draw.ellipse((240, 200, 400, 360), fill="red", outline="black", width=5)

    left, top, right, bottom = bounds(image)

    assert (left, top) == pytest.approx((100, 200), abs=3)
    assert (right, bottom) == pytest.approx((400, 360), abs=3)


def test_a_speck_far_from_the_subject_is_ignored() -> None:
    image = Image.new("RGB", (512, 512), "white")
    draw = ImageDraw.Draw(image)
    draw.ellipse((150, 150, 400, 400), fill="blue")
    draw.ellipse((20, 20, 30, 30), fill="black")

    assert bounds(image) == pytest.approx((150, 150, 400, 400), abs=3)


def test_a_coloured_background_is_not_the_subject() -> None:
    image = Image.new("RGB", (512, 512), (250, 240, 200))
    ImageDraw.Draw(image).ellipse((150, 150, 400, 400), fill="blue")

    assert bounds(image) == pytest.approx((150, 150, 400, 400), abs=3)


def test_a_framed_image_is_generated_again(monkeypatch: pytest.MonkeyPatch) -> None:
    framed = Image.new("RGB", (512, 512), "white")
    ImageDraw.Draw(framed).rectangle((4, 4, 507, 507), outline="black", width=5)
    good = circle_image()
    calls = fake_images(monkeypatch, [framed, good])

    drawing = generate_points("a wheel", hf_token="t")

    assert len(calls) == 2
    assert drawing.image is good


# --- A stalled provider ----------------------------------------------------------------------------


def test_a_stalled_image_call_is_made_again(monkeypatch: pytest.MonkeyPatch) -> None:
    good = circle_image()
    calls = fake_images(monkeypatch, [InferenceTimeoutError("stalled"), good])

    drawing = generate_points("a wheel", hf_token="t")

    assert len(calls) == 2
    assert drawing.image is good


def test_a_slow_image_call_is_doubled_and_the_first_answer_wins(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    good = circle_image()
    stalled = threading.Event()
    calls: list[str] = []

    def generate_image(concept: str, hf_token: str | None) -> Image.Image:
        calls.append(concept)
        if len(calls) == 1:
            stalled.wait(5)  # the first call stalls; the second answers at once
            return blank_image()
        return good

    monkeypatch.setattr(drawing_generator, "_generate_image", generate_image)
    monkeypatch.setattr(drawing_generator, "HEDGE_AFTER_S", 0.05)
    try:
        drawing = generate_points("a wheel", hf_token="t")
    finally:
        stalled.set()

    # Returned while the first call was still stalled, from the second one's image.
    assert drawing.image is good
    assert calls == ["a wheel", "a wheel"]


def test_a_quick_image_call_is_not_doubled(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = fake_images(monkeypatch, [circle_image()])
    monkeypatch.setattr(drawing_generator, "HEDGE_AFTER_S", 0.5)

    generate_points("a wheel", hf_token="t")

    assert len(calls) == 1


def test_another_network_failure_is_raised_at_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = fake_images(monkeypatch, [ConnectionError("offline"), circle_image()])

    with pytest.raises(ConnectionError):
        generate_points("a wheel", hf_token="t")
    assert len(calls) == 1
