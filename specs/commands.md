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
| `prepare_drawing(item)` | async, network | Writes `secret_item` and `drawing_status = generating`, generates the points and the source image, writes `drawing_points`, `drawing_image` and `ready`. Refused while a picture is being generated, once one is ready, and once the round has its drawing. No reply of it repeats the item: the conversation shows every Command's result ([page.md](page.md), "The secret"). |
| `start_drawing()` | long-running | Requires `drawing_status = ready` and a point list. Writes `running`, plays the drawing on the `Drawer`, then writes `done` or `stopped`. Its completion wakes the host. |
| `stop_drawing()` | sync | Asks the running drawing to finish at the next segment. |
| `start_grace_period(seconds)` | long-running | Writes `grace_ends_at` (now plus `seconds`), then `grace_status = running`, waits up to `seconds`, then writes `expired`; if stopped first, writes `cancelled`. Its completion wakes the host. |
| `stop_grace_period()` | sync | Asks the running countdown to finish early. No effect when none runs. |
| `end_round(outcome)` | sync | Commits `round_outcome` (`guessed`, `revealed` or `cancelled`), first-writer-wins, after stopping any running drawing and countdown. |
| `clear_drawing()` | sync | Clears the picture only: the drawing payload and the drawing surfaces. Does not touch the round. |

Each returns a short sentence the model reads as the result. A refusal is a returned sentence, never an exception: the host learns what to do instead.

**Replies say what comes next.** A reply that moves the round on ends with the next move and what to tell the players about it, for example `start_drawing`'s on a finished drawing: "The drawing is finished and nobody has guessed yet. Now, in the same response: tell the players the drawing is done and they have 20 seconds left to guess, and call start_grace_period(20)." The model reads a Command's result right before its next step, and in play this steered it far more surely than the same rule in its system prompt: with the rule alone, two models still started the drawing and the countdown without a word. That reply names the countdown, so `build_commands` takes `grace_seconds`. What must be said when a Command is *issued* is in its description instead: `prepare_drawing`'s tells the host to announce the drawing in the same response, and its reply asks for `start_drawing` with nothing added.

The game's own catalog holds **no expressive Command**: whether the host can show an emotion depends on its body, and a body brings its own Commands. The one exception is built from the body's: `celebrate` ("The celebration", below).

There is **no reveal Command**. The reveal is what the page shows once `round_outcome` is committed ([page.md](page.md)).

### The celebration

`celebrate()` exists only on a body that plays emotions, that is one whose Commands include `play_emotion(name)`. It takes no argument: it plays one emotion picked among `game.celebration_emotions` ([configuration.md](configuration.md)) through the body's own `play_emotion`, and completes when the emotion has played, which wakes the host for its words.

- **Why a Command of its own.** With `play_emotion` alone the host chose a happy emotion from the whole library at each right guess: one more thing to decide in the turn that must be quick, and a choice that could land on a long one (the library's dances last 17 seconds) while the players wait for the answer. The list keeps to happy emotions under 3.5 seconds.
- **`play_emotion` stays**, for the round's other moments (the reveal when time runs out, a very near miss), where the host picks.
- **Never the same twice in a row**, when the list gives a choice. A name the body does not play is skipped for the next one; when none plays, the reply is the body's own (motors off, say).
- `build_celebrate(play_emotion, emotions)` in `commands.py` builds it; the session registers it when it finds the body's `play_emotion` ([session.md](session.md)).

### The drawing is announced

The host always speaks before the drawing starts. `prepare_drawing`'s description asks for the announcement in the same response, but in real rounds the model left it out about half the time, saying its line a step later or not at all. So the session adds a WICA **response guard**, `announced_drawing` (`commands.py`): a response that calls `prepare_drawing` and says nothing to the players is rejected before anything of it is issued, and the model is called again with the correction (WICA's `Retry`, the rejected response shown so it repeats its tool calls).

- **Once only.** A second silent response is accepted: a rejected reaction issues nothing, and the round would wait for a drawing that never comes. The guard holds that one bit of state and resets it on every accepted response.
- **It costs a model call when it fires**, about a second, in place of the later step in which the host used to say its line.
- Response guards written by an application are experimental in WICA: the shape may change.

### Few moves to the drawing

`prepare_drawing` is one Command where there were two (`set_item`, `generate_drawing`), because each Command completion wakes a reasoning step and the players wait through every one ([game.md](game.md), "Few moves to the drawing"). It keeps what the two guaranteed:

- **The picture matches the secret.** Both come from the one `item` argument, in the same call.
- **The secret is in the World before the picture exists**, so the host reads it back in its prompt while the generation runs, and the phase is `choosing` meanwhile (`drawing_status = generating`, [world.md](world.md)).
- **A failed generation costs nothing.** The reply says so, `drawing_status` returns to unset, and the host calls `prepare_drawing` again with another item.

`start_drawing` stays a Command of its own. Merged into `prepare_drawing` it saved one more step, but the drawing then started while the host was still announcing it; making a Command wait for the host's voice was tried and dropped, as ordering that belongs to the agent's own steps.

### Round safety

Ending a round is atomic and stops the round's own work, so correctness never depends on the model issuing a well-timed sequence of calls.

- **`end_round` is first-writer-wins.** If `round_outcome` is already set, the call is refused and the outcome stands. A correct guess racing an expiring clock commits exactly one outcome.
- **`end_round` tears down before committing.** It stops the drawing and sets the grace-stop signal, then writes the outcome. The host is still taught to stop explicitly first ([game.md](game.md)); this is the backstop.
- **`start_round` is refused while a round is live**, that is while the phase is `choosing`, `drawing` or `grace`. The phase is computed on the spot with `derive_phase` from the raw entries, not read from `game_phase`, whose listener runs asynchronously.
- **A round is drawn once.** `prepare_drawing` is refused while a picture is being generated, once one is ready, once the phase is `drawing` or `grace`, and in a resolved round (which needs `start_round` first). `start_drawing` is refused unless a picture is ready, so a drawing is never replayed.
- **A picture never lands in a round that moved on.** The generation takes seconds, and the round can end or restart meanwhile. Each `prepare_drawing`, and each reset of the drawing, moves a counter private to the closure; when its picture arrives, a `prepare_drawing` whose turn has passed, or whose round has an outcome, writes nothing and says so.
- **A cancelled Command leaves the round playable.** `prepare_drawing` cancelled while generating (WICA's `cancel_command`) returns `drawing_status` to unset, so the host can prepare again; `start_drawing` cancelled while drawing writes `stopped`.

These guards are sound because the agent, the Commands and the World listeners all run on one cooperative event loop, and `World.update` commits synchronously: a guard reading `world.get(...)` sees committed state.

**The grace-stop signal.** `start_grace_period` waits on an `asyncio.Event` with a timeout. On timeout it writes `expired`. When the signal is set, by `stop_grace_period` or by `end_round`, it wakes early and writes `cancelled`, never `expired`. Each start clears the signal first, so a stale stop cannot leak into the next round. Without this, a countdown overtaken by a correct guess would still fire later and could write `expired` into the following round.

### Building the Commands

```python
def build_commands(
    world: World,
    drawer: Drawer,
    *,
    generate: Callable[[str], GeneratedDrawing],
    grace_seconds: int = 20,
) -> list[Callable[..., Any]]
```

- The Commands are closures over `world`, `drawer` and `generate`, so their signatures carry only real game arguments. Neither the World nor the Drawer reaches the tool schema.
- The session constructs the single `Drawer` and passes it in, so the board can subscribe to the same instance ([session.md](session.md)).
- `generate` is the blocking concept-to-points function ([drawing.md](drawing.md)), already bound to its settings by the session. `prepare_drawing` runs it in a worker thread so the loop is not stalled. It is a parameter so the fast tests pass a fake and never touch the network.
- The grace-stop `asyncio.Event` and the drawing-turn counter are private to the closure.
- The list is returned in registration order.

`commands.py` and `world.py` are the only modules that write the game's World entries.

### Failure of the generator

`prepare_drawing` catches a failure of `generate` (no network, no token, no traceable outline after its retries) and returns it as a sentence, leaving the drawing payload unset. The host can then pick another item or tell the players. The round stays in `choosing`.

## Open questions

- **Splitting the module.** Round Commands and drawing Commands share one closure because `end_round` and `start_round` reach into both. Split only if the module grows unwieldy.
- **Stopping at session end.** When a session is stopped mid-round, WICA cancels the running Commands as it closes. Whether the Commands need a teardown of their own beyond that is for the plan to confirm ([session.md](session.md), "Teardown").
