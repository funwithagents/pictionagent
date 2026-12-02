---
code:
  - src/pictionagent/commands.py
tests:
  - tests/test_commands.py
---

# Commands

**Status:** Implemented

## Purpose

Everything the host can do in the game: the full catalog of game Commands, each with its effect on the World and the engine it drives. Implemented in `commands.py` as plain functions; their type hints and docstrings are what the model sees as tools.

Out of scope: the entries these Commands read and write ([world.md](world.md)), the drawing mechanics they wrap ([drawing.md](drawing.md)), and the Commands that are not the game's — the host's voice, a body's actions, and WICA's own `cancel_command` ([session.md](session.md), "Wiring").

## Decided

### The catalog

| Command | Kind | Effect |
|---|---|---|
| `start_round()` | sync | Opens a fresh round: resets `round_outcome`, `grace_status`, `grace_ends_at`, `secret_item` and the drawing payload, and clears the drawing surfaces. Keeps `selected_category`. Refused while a round is live. |
| `set_category(category)` | sync | Writes `selected_category` if the argument matches an entry of `categories` (case-insensitive, stored in its canonical form); otherwise refuses and lists the categories. |
| `set_item(item)` | sync | Writes `secret_item`. Its reply does not repeat the item: the conversation shows every Command's result ([page.md](page.md), "The secret"). |
| `generate_drawing()` | async, network | Reads `secret_item` (refuses if unset), generates the points and the source image, writes `drawing_points`, `drawing_image`, and `drawing_status = ready`. |
| `start_drawing()` | long-running | Requires `drawing_status = ready` and a point list. Writes `running`, plays the drawing on the `Drawer`, then writes `done` or `stopped`. Its completion wakes the host. |
| `stop_drawing()` | sync | Asks the running drawing to finish at the next segment. |
| `start_grace_period(seconds)` | long-running | Writes `grace_ends_at` (now plus `seconds`), then `grace_status = running`, waits up to `seconds`, then writes `expired`; if stopped first, writes `cancelled`. Its completion wakes the host. |
| `stop_grace_period()` | sync | Asks the running countdown to finish early. No effect when none runs. |
| `end_round(outcome)` | sync | Commits `round_outcome` (`guessed`, `revealed` or `cancelled`), first-writer-wins, after stopping any running drawing and countdown. |
| `clear_drawing()` | sync | Clears the picture only: the drawing payload and the drawing surfaces. Does not touch the round. |

Each returns a short sentence the model reads as the result. A refusal is a returned sentence, never an exception: the host learns what to do instead.

**Replies say what comes next.** A reply that moves the round on ends with the next move and what to tell the players about it, for example `generate_drawing`'s: "ready to draw. Now, in the same response: tell the players the drawing is starting and they can guess at any time, and call start_drawing." The model reads a Command's result right before its next step, and in play this steered it far more surely than the same rule in its system prompt: with the rule alone, two models still started the drawing and the countdown without a word. `start_drawing`'s reply on a finished drawing names the countdown, so `build_commands` takes `grace_seconds`.

There is **no expressive Command** in the game. Whether the host can show an emotion depends on its body, and a body brings its own Commands.

There is **no reveal Command**. The reveal is what the page shows once `round_outcome` is committed ([page.md](page.md)).

`generate_drawing` takes no item argument on purpose: with one, the picture could differ from the stored secret.

### Round safety

Ending a round is atomic and stops the round's own work, so correctness never depends on the model issuing a well-timed sequence of calls.

- **`end_round` is first-writer-wins.** If `round_outcome` is already set, the call is refused and the outcome stands. A correct guess racing an expiring clock commits exactly one outcome.
- **`end_round` tears down before committing.** It stops the drawing and sets the grace-stop signal, then writes the outcome. The host is still taught to stop explicitly first ([game.md](game.md)); this is the backstop.
- **`start_round` is refused while a round is live**, that is while the phase is `choosing`, `drawing` or `grace`. The phase is computed on the spot with `derive_phase` from the raw entries, not read from `game_phase`, whose listener runs asynchronously.

These guards are sound because the agent, the Commands and the World listeners all run on one cooperative event loop, and `World.update` commits synchronously: a guard reading `world.get(...)` sees committed state.

**The grace-stop signal.** `start_grace_period` waits on an `asyncio.Event` with a timeout. On timeout it writes `expired`. When the signal is set, by `stop_grace_period` or by `end_round`, it wakes early and writes `cancelled`, never `expired`. Each start clears the signal first, so a stale stop cannot leak into the next round. Without this, a countdown overtaken by a correct guess would still fire later and could write `expired` into the following round.

### Building the Commands

```python
def build_commands(
    world: World,
    drawer: Drawer,
    *,
    generate: Callable[[str], GeneratedDrawing],
) -> list[Callable[..., Any]]
```

- The Commands are closures over `world`, `drawer` and `generate`, so their signatures carry only real game arguments. Neither the World nor the Drawer reaches the tool schema.
- The session constructs the single `Drawer` and passes it in, so the board can subscribe to the same instance ([session.md](session.md)).
- `generate` is the blocking concept-to-points function ([drawing.md](drawing.md)), already bound to its settings by the session. `generate_drawing` runs it in a worker thread so the loop is not stalled. It is a parameter so the fast tests pass a fake and never touch the network.
- The grace-stop `asyncio.Event` is private to the closure.
- The list is returned in registration order.

`commands.py` and `world.py` are the only modules that write the game's World entries.

### Failure of the generator

`generate_drawing` catches a failure of `generate` (no network, no token, no traceable outline after its retries) and returns it as a sentence, leaving the drawing payload unset. The host can then pick another item or tell the players. The round stays in `choosing`.

## Open questions

- **Splitting the module.** Round Commands and drawing Commands share one closure because `end_round` and `start_round` reach into both. Split only if the module grows unwieldy.
- **Stopping at session end.** When a session is stopped mid-round, WICA cancels the running Commands as it closes. Whether the Commands need a teardown of their own beyond that is for the plan to confirm ([session.md](session.md), "Teardown").
