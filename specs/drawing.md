---
code:
  - src/pictionagent/drawer.py
  - src/pictionagent/drawing_generator.py
tests:
  - tests/test_drawer.py
  - tests/test_drawing_generator.py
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

1. The concept becomes an image: FLUX.1-dev through Hugging Face Inference, provider `"auto"`, 512×512, with a prompt asking for a very simplified black-on-white line drawing of the general shape.
2. OpenCV extracts the largest outer contour (grayscale, inverted binary threshold at 127).
3. The contour is resampled by arc length to `n_points` (default 60).

- **One call, two outputs.** It returns the points and the image they were traced from. The points drive playback; the image is kept for the end-of-round reveal. Returning both avoids a second generation.
- **Blank images are retried.** The model sometimes returns an image with no traceable outline. `generate_points` regenerates up to `MAX_GENERATION_ATTEMPTS = 5` times and raises only if every attempt is blank.
- **The token is an argument.** The generator reads no environment variable. The session resolves the token from the variable the `game` section names ([configuration.md](configuration.md)) and binds it.
- **Only the image call touches the network.** The contour extraction and the resampling are local. The fast tests fake the image call alone and run the real extraction; the live test skips without the token ([testing.md](testing.md)).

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
- **Generator settings.** The model, the provider routing and the threshold are fixed constants. Revisit if quality or availability disappoints.
