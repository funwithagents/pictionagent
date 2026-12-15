---
code:
  - src/pictionagent/capabilities/game/drawer.py
  - src/pictionagent/capabilities/game/drawing_generator.py
tests:
  - tests/capabilities/game/test_drawer.py
  - tests/capabilities/game/test_drawing_generator.py
  - tests-e2e/test_drawing_live.py
---

# Drawing

**Status:** Implemented

## Purpose

The neutral surface between what to draw and what draws it: the point and segment model, the generator that turns a concept into points, and the `Drawer` that plays a point list back over time.

Both modules are **World-free engines**. They take explicit arguments, return plain values and publish events; they know nothing of a secret item, a round or a config. All World reads and writes around them are the drawing Commands' ([commands.md](commands.md)). This is what lets the same engine feed the page's canvas today and a physical arm later.

## Decided

### Points and segments

- A drawing is an ordered list of `Point(x, y)` in a fixed 512×512 space.
- Consecutive points form segments, and the last point connects back to the first: N points make a single closed polygon of N segments. Fewer than two points make none.
- A `Segment` is a pair of points.

### The generator (`drawing_generator.py`)

```python
def generate_points(
    concept: str,
    *,
    hf_token: str | None,
    n_points: int = DEFAULT_N_POINTS,
) -> GeneratedDrawing   # (points: list[Point], image: PIL.Image)
```

The pipeline, adapted from the public `concept-to-drawing-points` Space:

1. The concept becomes an image: Z-Image-Turbo through Hugging Face Inference, provider `fal-ai`, 512×512, with a prompt asking for a simple flat cartoon of one whole, centered subject, with a bold black outline, on a plain white background and nothing else.
2. The subject's silhouette is isolated and its outline traced (`extract_outline`, below).
3. The outline is resampled by arc length to `n_points` (default 60).

- **A full drawing, easy to isolate.** The image is shown at the reveal, so it is a real drawing, not a bare contour. The prompt only asks for what makes its subject separable: one subject, whole, a bold outline, a plain background, no shadow, ground, scenery, text or frame.
- **The model and its provider are chosen on measurements.** Z-Image-Turbo on `fal-ai` answers in about 2.2 s (FLUX.1-dev, the first choice, took about 3 s) and gave the cleanest, most recognizable subjects of the models tried. Fewer steps or a smaller image do not lower that time. The provider is pinned because `"auto"` may route the same model to one several times slower.

**The outline is the whole subject's** (`extract_outline`). Tracing the largest contour of the dark pixels, the first approach, went wrong in three ways: a gap in a line reduced the outline to the line itself or to one part of the subject, a pale line was not seen at all, and a large inner shape could win over the real outline. So the subject is isolated first:

1. **The background** is the median colour of the image's border. A pixel is part of the drawing when one of its colour channels differs from it by more than 40, whatever its own colour.
2. **The silhouette** is the drawing plus everything the image's border cannot reach: what the lines enclose is filled. Gaps in the lines are closed first, with the smallest kernel (none, then 5, 9, 15 pixels) whose filled area reaches 90% of the largest kernel's: as little as it takes, since closing also merges nearby details.
3. **Specks** (parts under 5% of the largest part's area) are dropped. **Parts drawn apart** are joined by the smallest closing that makes them one; parts too far apart stay apart, and the largest is traced.
4. The outline is the silhouette's outer contour.

An image with no subject, or whose subject covers more than 90% of it (a frame, a filled background), has no traceable outline.

- **One call, two outputs.** It returns the points and the image they were traced from. The points drive playback; the image is kept for the end-of-round reveal. Returning both avoids a second generation.
- **A slow call is doubled.** An image comes back in 2 to 3.5 s, but now and then the provider stalls for 10 s and more (seen three times in about a hundred calls), while a fresh call made meanwhile answers normally. So a call still unanswered after `HEDGE_AFTER_S = 4` is doubled by a second one, and the first answer wins (`_first_image`): a stall costs about 6 s instead of 12 and more. A call is abandoned after `IMAGE_TIMEOUT_S = 10`; when both calls are, the attempt counts as one of those below.
- **Untraceable images are retried.** The model sometimes returns an image with no traceable outline (blank, or framed). `generate_points` makes up to `MAX_GENERATION_ATTEMPTS = 5` attempts in all and raises only if every one is untraceable or stalled.
- **The token is an argument.** The generator reads no environment variable. The session resolves the token from the variable the `game` section names ([configuration.md](configuration.md)) and binds it.
- **Only the image call touches the network.** The outline extraction and the resampling are local. The fast tests fake the image call alone and run the real extraction; the live test skips without the token ([testing.md](testing.md)).

### The `Drawer` (`drawer.py`)

A small playback device, built with its pace (`Drawer(delay_ms=...)`) and reused across rounds. It exposes two public events, on WICA's `Event[T]` primitive, which consumers subscribe to:

- `segment_drawn: Event[Segment]`, once per segment during playback;
- `drawing_cleared: Event[None]`, when the surfaces should be wiped.

**Playback.** `await drawer.start_drawing(points)` walks the segments in order. For each one it checks the stop signal, **paces** the segment, then **publishes** it. It returns how it ended: `"Drew all N segments."` or `"Stopped after i/N segments."`. One drawing at a time: a second call while one runs raises.

**Pace, then publish.** Pacing is a sleep of `delay_ms` (default `SEGMENT_DELAY_MS = 250`), which gives the drawing its "being drawn" feel. It stands in for a physical tool's motion: an arm would draw the segment at this step, its motion being the pace, and the event would still be published after it. An arm therefore belongs in the pace step and must not be a subscriber of `segment_drawn`, or it would draw each segment only after it had been paced.

**Graceful stop.** `stop_drawing()` sets a private `asyncio.Event`; the playback loop sees it at the next segment boundary and returns a "stopped" summary. The signal is cleared at the start of each drawing, so a stop arriving with nothing drawing is harmless. This is deliberately not a cancellation: the Command completes normally and says why it stopped, and a physical tool would be left at a clean boundary.

**Clearing.** `clear_drawing()` only publishes `drawing_cleared`. It holds no drawing state and does not stop a running drawing.

### What the engine does not do

- **It does not reveal the source image.** Showing the traced picture is a screen-only affordance that an arm cannot perform, so it is not a `Drawer` event. The image travels through the World and the page shows it ([page.md](page.md)).
- **It does not write status.** `drawing_status` is the Commands' to maintain.

## Open questions

- **Pace and fidelity.** `SEGMENT_DELAY_MS = 250` and `DEFAULT_N_POINTS = 60` make a drawing of about fifteen seconds: long enough to watch it take shape and guess while it does (40 ms, the first value, finished in under three). Both are settings of the `game` section.
- **Multi-stroke drawings.** A single closed outline is crude. A later generator could emit several strokes with pen-up gaps; a stroke is a run of segments, so the model extends naturally. Deferred.
- **A physical drawing surface.** The pace step is where an arm plugs in; how one is configured and whether it is a capability of the session is undecided. Deferred.
- **Generator settings.** The model, its provider and the extraction's thresholds are fixed constants. Revisit if quality or availability disappoints.
- **Inner lines.** The outline alone loses what is inside the subject (a bicycle's frame, a face). See "Multi-stroke drawings".
