"""The World-free concept-to-points generator (specs/drawing.md), adapted from the public
`concept-to-drawing-points` Space: a concept becomes a FLUX.1-dev image through Hugging Face
Inference, OpenCV extracts its largest outer contour, and the contour is resampled by arc length.

Only ``_generate_image`` touches the network; the contour extraction and the resampling are local,
so the fast tests fake that one function and run the rest for real. The token is an argument: the
generator reads no environment variable (the session resolves it from the variable the `game`
section names).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import cv2
import numpy as np
from huggingface_hub import InferenceClient
from PIL import Image

from pictionagent.drawer import Point


@dataclass(frozen=True)
class GeneratedDrawing:
    """What one generation yields: the points to draw, and the image they were traced from (kept
    for the end-of-round reveal; the engine only returns it)."""

    points: list[Point]
    image: Image.Image


# "auto" lets Hugging Face route to whichever provider serves the model for the caller's token.
IMAGE_GENERATION_INFERENCE_PROVIDER: Literal["auto"] = "auto"
IMAGE_GENERATION_MODEL_ID = "black-forest-labs/FLUX.1-dev"
IMAGE_SIZE = 512
DEFAULT_N_POINTS = 60
# The model sometimes returns an image with no traceable outline; it is regenerated this many times.
MAX_GENERATION_ATTEMPTS = 5

_PROMPT_TEMPLATE = (
    "For a guessing game, please generate a very simplified 2D drawing of the general "
    "shape (by using only black lines on white background) of the following: {concept}"
)


def _generate_image(concept: str, hf_token: str | None) -> Image.Image:
    """The concept as a 512x512 FLUX.1-dev image. The one network call."""
    client = InferenceClient(
        provider=IMAGE_GENERATION_INFERENCE_PROVIDER, token=hf_token
    )
    return client.text_to_image(
        prompt=_PROMPT_TEMPLATE.format(concept=concept),
        model=IMAGE_GENERATION_MODEL_ID,
        height=IMAGE_SIZE,
        width=IMAGE_SIZE,
    )


def extract_largest_contour(image: Image.Image) -> list[Point]:
    """The largest outer contour of *image*, as an ordered point list: grayscale, inverted binary
    threshold at 127, external contours only. Raises ``ValueError`` when there is none."""
    gray = np.array(image.convert("L"))
    _, thresh = cv2.threshold(gray, 127, 255, cv2.THRESH_BINARY_INV)
    contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not contours:
        raise ValueError("no contour found in the generated image")
    largest = max(contours, key=cv2.contourArea)
    return [Point(float(pt[0][0]), float(pt[0][1])) for pt in largest]


def resample_closed(points: list[Point], n: int) -> list[Point]:
    """*points*, a closed outline, resampled to exactly *n* points evenly spaced along its length."""
    pts = np.array(points, dtype=np.float64)
    closed = np.vstack([pts, pts[0]])
    deltas = closed[1:] - closed[:-1]
    lengths = np.hypot(deltas[:, 0], deltas[:, 1])
    cumulative = np.concatenate([[0.0], np.cumsum(lengths)])
    targets = np.linspace(0.0, float(cumulative[-1]), n + 1)[:-1]
    xs = np.interp(targets, cumulative, closed[:, 0])
    ys = np.interp(targets, cumulative, closed[:, 1])
    return [Point(float(x), float(y)) for x, y in zip(xs, ys, strict=True)]


def generate_points(
    concept: str, *, hf_token: str | None, n_points: int = DEFAULT_N_POINTS
) -> GeneratedDrawing:
    """*concept* as a drawing of exactly *n_points* points, and the image it was traced from.

    A blank image (no traceable outline) is regenerated, up to ``MAX_GENERATION_ATTEMPTS`` times;
    ``ValueError`` only if every attempt is blank. Network failures propagate as raised."""
    last_error: ValueError | None = None
    for _ in range(MAX_GENERATION_ATTEMPTS):
        image = _generate_image(concept, hf_token)
        try:
            outline = extract_largest_contour(image)
        except ValueError as exc:
            last_error = exc
            continue
        return GeneratedDrawing(points=resample_closed(outline, n_points), image=image)
    raise ValueError(
        f"no traceable outline after {MAX_GENERATION_ATTEMPTS} generation attempts "
        f"for {concept!r}"
    ) from last_error
