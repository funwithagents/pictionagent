# A faster image and a whole outline

**Status:** Done

Implements `specs/drawing.md` ("The generator"): the image comes from a faster model with a prompt that makes its subject easy to isolate, and the outline is traced from the subject's filled silhouette instead of the largest contour of the dark pixels. It leaves the Commands, the point count and the playback untouched.

## Scope

- `src/pictionagent/drawing_generator.py` — the model, its pinned provider and the prompt; `extract_outline` replaces `extract_largest_contour`
- `tests/test_drawing_generator.py` — the outline of a broken line, a pale line, an inner shape, separate parts, a speck, a coloured background, a framed image
- `specs/drawing.md` — the pipeline, the measurements behind the model, the extraction
- `AGENTS.md`, `pyproject.toml` — the generator's one-line descriptions

## Steps

1. Measure the candidates served by Hugging Face Inference on the same concepts: time per image and how their subjects trace. Kept: Z-Image-Turbo on `fal-ai`, about 2.2 s (FLUX.1-dev: about 3 s; the same models on another provider: 5 to 18 s).
2. Replace the prompt: a simple flat cartoon, one whole centered subject, bold black outline, plain white background, nothing else.
3. Replace the extraction: background from the border's colour, the drawing as what differs from it, gaps closed as little as it takes, the enclosed areas filled, specks dropped, separate parts joined, the outer contour traced. An image with no subject or no plain background raises, and is generated again.
4. Tests for each failure the first extraction had, on drawn images.
5. A slow image call doubled after 4 s, the first answer winning, and a timeout on each call (added after calls stalled for 12 and 16 s in timed rounds).

## Verification

- `uv run pytest tests/test_drawing_generator.py`, then lint, type check and the full fast tier.
- Live: `generate_points` on 16 concepts not used while tuning, each outline checked against its image: all traced whole, 2.2 s median.
