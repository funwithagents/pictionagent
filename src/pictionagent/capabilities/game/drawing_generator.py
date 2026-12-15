"""The World-free concept-to-points generator (specs/drawing.md), adapted from the public
`concept-to-drawing-points` Space: a concept becomes a Z-Image-Turbo cartoon through Hugging Face
Inference, the subject's silhouette is isolated from the background and its outline traced, and
the outline is resampled by arc length.

Only ``_generate_image`` touches the network (``_first_image`` calls it, twice when the provider
stalls); the outline extraction and the resampling are local,
so the fast tests fake that one function and run the rest for real. The token is an argument: the
generator reads no environment variable (the session resolves it from the variable the `game`
section names).
"""

from __future__ import annotations

from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass
from typing import Literal

import cv2
import numpy as np
from huggingface_hub import InferenceClient
from huggingface_hub.errors import InferenceTimeoutError
from PIL import Image

from pictionagent.capabilities.game.drawer import Point


@dataclass(frozen=True)
class GeneratedDrawing:
    """What one generation yields: the points to draw, and the image they were traced from (kept
    for the end-of-round reveal; the engine only returns it)."""

    points: list[Point]
    image: Image.Image


# The provider is pinned: it answered in about 2 s when measured, and "auto" may route the same
# model to one several times slower.
IMAGE_GENERATION_INFERENCE_PROVIDER: Literal["fal-ai"] = "fal-ai"
IMAGE_GENERATION_MODEL_ID = "Tongyi-MAI/Z-Image-Turbo"
IMAGE_SIZE = 512
DEFAULT_N_POINTS = 60
# The model sometimes returns an image with no traceable outline, and the provider sometimes
# stalls; the image is generated again, up to this many times in all.
MAX_GENERATION_ATTEMPTS = 5
# An image comes back in 2 to 3.5 s; now and then a call stalls for 10 s and more. A call still
# unanswered after HEDGE_AFTER_S is doubled by a second one and the first answer wins; a call is
# abandoned altogether after IMAGE_TIMEOUT_S.
HEDGE_AFTER_S = 4.0
IMAGE_TIMEOUT_S = 10.0

# A full drawing, shown at the reveal, yet easy to isolate: one subject, a bold outline, and
# nothing else on a plain background.
_PROMPT_TEMPLATE = (
    "A simple flat cartoon drawing of {concept}, for a guessing game. One single subject, shown "
    "whole from its most recognizable angle, centered with empty margin all around. Bold black "
    "outline, flat colors, on a plain pure white background. No shadow, no ground, no scenery, "
    "no text, no frame."
)

# A pixel belongs to the drawing when one of its colour channels is this far from the background's.
_INK_DISTANCE = 40
# Gap-closing kernel sizes tried in order, in pixels of the 512 space (1: none).
_GAP_KERNELS = (1, 5, 9, 15)
# The smallest closing whose filled subject reaches this share of the largest closing's is kept.
_FILLED_SHARE = 0.9
# A part smaller than this share of the largest one is a speck, not a part of the subject.
_PART_SHARE = 0.05
# A subject covering more than this share of the image is a frame or a filled background.
_MAX_COVERAGE = 0.9


def _generate_image(concept: str, hf_token: str | None) -> Image.Image:
    """The concept as a 512x512 Z-Image-Turbo image. The one network call."""
    client = InferenceClient(
        provider=IMAGE_GENERATION_INFERENCE_PROVIDER,
        token=hf_token,
        timeout=IMAGE_TIMEOUT_S,
    )
    return client.text_to_image(
        prompt=_PROMPT_TEMPLATE.format(concept=concept),
        model=IMAGE_GENERATION_MODEL_ID,
        height=IMAGE_SIZE,
        width=IMAGE_SIZE,
    )


def _first_image(concept: str, hf_token: str | None) -> Image.Image:
    """The concept as an image, from the first of up to two calls to answer: the second is made
    only when the first has not answered after ``HEDGE_AFTER_S``. Raises the first call's error
    when no call succeeds. The slower call is left to finish on its own, its image unused."""
    pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="drawing-image")
    try:
        calls: list[Future[Image.Image]] = [
            pool.submit(_generate_image, concept, hf_token)
        ]
        done, _ = wait(calls, timeout=HEDGE_AFTER_S)
        if not done:
            calls.append(pool.submit(_generate_image, concept, hf_token))
        pending = set(calls)
        while pending:
            done, pending = wait(pending, return_when=FIRST_COMPLETED)
            for call in done:
                if call.exception() is None:
                    return call.result()
        return calls[0].result()  # no call succeeded: raises the first one's error
    finally:
        pool.shutdown(wait=False)


def _ellipse(size: int) -> np.ndarray:
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))


def _filled(ink: np.ndarray) -> np.ndarray:
    """*ink* with everything the image's border cannot reach added to it: the lines, and whatever
    they enclose."""
    flood = np.pad(ink, 1)
    cv2.floodFill(flood, None, (0, 0), 2)
    return (flood[1:-1, 1:-1] != 2).astype(np.uint8)


def _subject_mask(image: Image.Image) -> np.ndarray:
    """The subject of *image* as a filled mask (1 inside, 0 outside), in one piece when its parts
    can be joined. Raises ``ValueError`` when there is no subject."""
    rgb = np.asarray(image.convert("RGB")).astype(np.int16)
    height, width = rgb.shape[:2]
    unit = min(height, width) / IMAGE_SIZE

    # The background is the colour of the image's border; the drawing is what differs from it,
    # whatever its own colour (a pale grey line, a yellow fill).
    border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    background = np.median(border, axis=0)
    ink = (np.abs(rgb - background).max(axis=2) > _INK_DISTANCE).astype(np.uint8)

    # Fill what the lines enclose. Through a gap in a line the background leaks inside and only
    # the line itself is left, so gaps are closed first: as little as it takes, because closing
    # also merges nearby details (two legs side by side).
    fills: list[np.ndarray] = []
    for kernel in _GAP_KERNELS:
        size = max(1, round(kernel * unit)) | 1
        closed = (
            ink if size == 1 else cv2.morphologyEx(ink, cv2.MORPH_CLOSE, _ellipse(size))
        )
        fills.append(_filled(closed))
    most = int(fills[-1].sum())
    subject = next(fill for fill in fills if int(fill.sum()) >= _FILLED_SHARE * most)

    count, labels, stats, _ = cv2.connectedComponentsWithStats(subject, connectivity=8)
    if count <= 1:
        raise ValueError("no subject found in the generated image")
    areas = stats[1:, cv2.CC_STAT_AREA]
    parts = [i + 1 for i, area in enumerate(areas) if area >= _PART_SHARE * areas.max()]
    subject = np.isin(labels, parts).astype(np.uint8)
    if int(subject.sum()) > _MAX_COVERAGE * height * width:
        raise ValueError("the generated image has no plain background")

    # Join the parts drawn apart (a wheel next to its frame) with the smallest bridge that does;
    # parts too far apart stay apart, and the largest is traced.
    size = max(1, round(_GAP_KERNELS[1] * unit)) | 1
    while len(parts) > 1 and size < min(height, width) // 4:
        size = size * 2 + 1
        joined = cv2.morphologyEx(subject, cv2.MORPH_CLOSE, _ellipse(size))
        if cv2.connectedComponents(joined, connectivity=8)[0] == 2:
            return joined
    return subject


def extract_outline(image: Image.Image) -> list[Point]:
    """The outline of the subject of *image*, as an ordered point list.

    The subject is everything that differs from the background, with what its lines enclose: its
    whole silhouette, never one of its parts or an inner shape. Small gaps in the lines are
    closed, and separate parts are joined when they are close enough. Raises ``ValueError`` when
    the image holds no subject on a plain background."""
    contours, _ = cv2.findContours(
        _subject_mask(image), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE
    )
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

    An image with no traceable outline, and a call the provider stalls on, are made again, up to
    ``MAX_GENERATION_ATTEMPTS`` times in all; ``ValueError`` only if every attempt fails that way.
    Other network failures propagate as raised."""
    last_error: Exception | None = None
    for _ in range(MAX_GENERATION_ATTEMPTS):
        try:
            image = _first_image(concept, hf_token)
            outline = extract_outline(image)
        except (ValueError, InferenceTimeoutError) as exc:
            last_error = exc
            continue
        return GeneratedDrawing(points=resample_closed(outline, n_points), image=image)
    raise ValueError(
        f"no traceable drawing after {MAX_GENERATION_ATTEMPTS} generation attempts "
        f"for {concept!r}"
    ) from last_error
