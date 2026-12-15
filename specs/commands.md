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
| `draw_item(item)` | long-running, network | Writes `secret_item` and `drawing_status = generating`, generates the points and the source image, writes `drawing_points`, `drawing_image` and `running`, plays the drawing on the `Drawer`, then writes `done` or `stopped`. Its completion wakes the host. Refused while a picture is being generated, and once the round has its drawing. No reply of it repeats the item: the conversation shows every Command's result ([page.md](page.md), "The secret"). |
| `stop_drawing()` | sync | Asks the running drawing to finish at the next segment. |
| `start_grace_period(seconds)` | long-running | Writes `grace_status = running`, waits until the host's voice has finished the line announcing the countdown ("The countdown starts once heard", below), then writes `grace_ends_at` (now plus `seconds`), waits up to `seconds`, then writes `expired`; if stopped first, during the line or the countdown, writes `cancelled`. Its completion wakes the host. |
| `stop_grace_period()` | sync | Asks the running countdown to finish early. No effect when none runs. |
| `end_round(outcome)` | sync | Commits `round_outcome` (`guessed`, `revealed` or `cancelled`), first-writer-wins, after stopping any running drawing and countdown. |
| `clear_drawing()` | sync | Clears the picture only: the drawing payload and the drawing surfaces. Does not touch the round. |

Each returns a short sentence the model reads as the result. A refusal is a returned sentence, never an exception: the host learns what to do instead.

**Replies say what comes next.** A reply that moves the round on ends with the next move and what to tell the players about it, for example `draw_item`'s on a finished drawing: "The drawing is finished and nobody has guessed yet. Now, in the same response: tell the players the drawing is done and they have 20 seconds left to guess, and call start_grace_period(20)." The model reads a Command's result right before its next step, and in play this steered it far more surely than the same rule in its system prompt: with the rule alone, two models still started the drawing and the countdown without a word. That reply names the countdown, so `build_commands` takes `grace_seconds`. What must be said when a Command is *issued* is in its description instead: `draw_item`'s asks for a few words in the same response, since nothing wakes the host before the drawing starts.

The game's own catalog holds **no expressive Command**: whether the host can show an emotion depends on its body, and a body brings its own Commands. The one exception is built from the body's: `celebrate` ("The celebration", below).

There is **no reveal Command**. The reveal is what the page shows once `round_outcome` is committed ([page.md](page.md)).

### The celebration

`celebrate()` exists only on a body that plays emotions, that is one whose Commands include `play_emotion(name)`. It takes no argument: it plays one emotion picked among `game.celebration_emotions` ([configuration.md](configuration.md)) through the body's own `play_emotion`, and completes when the emotion has played, which wakes the host for its words.

- **Why a Command of its own.** With `play_emotion` alone the host chose a happy emotion from the whole library at each right guess: one more thing to decide in the turn that must be quick, and a choice that could land on a long one (the library's dances last 17 seconds) while the players wait for the answer. The list keeps to happy emotions under 3.5 seconds.
- **`play_emotion` stays**, for the round's other moments (the reveal when time runs out, a very near miss), where the host picks.
- **Never the same twice in a row**, when the list gives a choice. A name the body does not play is skipped for the next one; when none plays, the reply is the body's own (motors off, say).
- `build_celebrate(play_emotion, emotions)` in `commands.py` builds it; the game's capability adds it when the session finds a `play_emotion` among the Commands of the capabilities it holds, the robot's `robot_control` ([capability.md](capability.md), "The celebration").

### The drawing is announced

The host always speaks before the drawing starts. `draw_item`'s description asks for a few words in the same response, but in real rounds the model left it out about half the time, saying its line a step later or not at all. So the session adds a WICA **response guard**, `announced_drawing` (`commands.py`): a response that calls `draw_item` and says nothing to the players is rejected before anything of it is issued, and the model is called again with the correction (WICA's `Retry`, the rejected response shown so it repeats its tool calls).

- **Once only.** A second silent response is accepted: a rejected reaction issues nothing, and the round would wait for a drawing that never comes. The guard holds that one bit of state and resets it on every accepted response.
- **It costs a model call when it fires**, about a second, in place of the later step in which the host used to say its line.
- Response guards written by an application are experimental in WICA: the shape may change.

### One move to the drawing

`draw_item` is one Command where there were three (`set_item`, `generate_drawing`, `start_drawing`), because each Command completion wakes a reasoning step and the players wait through every one ([game.md](game.md), "Few moves to the drawing"). It keeps what the three guaranteed:

- **The picture matches the secret.** Both come from the one `item` argument, in the same call.
- **The secret is in the World before the picture exists**, so the host reads it back in its prompt while the generation runs, and the phase is `choosing` meanwhile (`drawing_status = generating`, [world.md](world.md)).
- **A failed generation costs nothing.** The reply says so, `drawing_status` returns to unset, and the host calls `draw_item` again with another item.

Two other arrangements were tried and dropped. Making the Command wait for the host's voice before drawing: ordering that belongs to the agent's steps, not to a Command. Starting the drawing with a Command of its own (`prepare_drawing`, then `start_drawing`): one model call more, and a prepared drawing never started when its wake-up was dropped. The host's words are kept short instead, so they end before the picture is ready.

### Round safety

Ending a round is atomic and stops the round's own work, so correctness never depends on the model issuing a well-timed sequence of calls.

- **`end_round` is first-writer-wins.** If `round_outcome` is already set, the call is refused and the outcome stands. A correct guess racing an expiring clock commits exactly one outcome.
- **`end_round` tears down before committing.** It stops the drawing and sets the grace-stop signal, then writes the outcome. The host is still taught to stop explicitly first ([game.md](game.md)); this is the backstop.
- **`start_round` is refused while a round is live**, that is while the phase is `choosing`, `drawing` or `grace`. The phase is computed on the spot with `derive_phase` from the raw entries, not read from `game_phase`, whose listener runs asynchronously.
- **A round is drawn once.** `draw_item` is refused while a picture is being generated, once the phase is `drawing` or `grace`, and in a resolved round (which needs `start_round` first).
- **A picture never lands in a round that moved on.** The generation takes seconds, and the round can end or restart meanwhile. Each `draw_item`, and each reset of the drawing, moves a counter private to the closure; when its picture arrives, a `draw_item` whose turn has passed, or whose round has an outcome, writes nothing, draws nothing and says so.
- **A cancelled `draw_item` leaves the round playable.** Cancelled while generating (WICA's `cancel_command`), it returns `drawing_status` to unset so the host can draw again; cancelled while drawing, it writes `stopped`.

These guards are sound because the agent, the Commands and the World listeners all run on one cooperative event loop, and `World.update` commits synchronously: a guard reading `world.get(...)` sees committed state.

**The grace-stop signal.** `start_grace_period` waits on an `asyncio.Event` with a timeout. On timeout it writes `expired`. When the signal is set, by `stop_grace_period` or by `end_round`, it wakes early and writes `cancelled`, never `expired`. Each start clears the signal first, so a stale stop cannot leak into the next round. Without this, a countdown overtaken by a correct guess would still fire later and could write `expired` into the following round.

**The countdown starts once heard.** The host announces the countdown and calls `start_grace_period` in the same response, so the call starts while the announcement is still being spoken: counting from then would give the players less than they were told, and a countdown shorter than its announcement would end while the host still speaks. The host is taught to say nothing new while its voice runs, so it let that completion pass, and with nothing else to wake it the round never ended — measured in the end-to-end tier, with a 3-second grace and a line of about four. So the countdown waits for the voice first: the round is in its grace phase from the call (`running`, guessing open, a right guess stops it as during the countdown), and `grace_ends_at` is written when the line has been heard, so the page shows the countdown from there. Whether the voice is speaking is the session's to say: `build_commands` takes `voice_busy`, a call of the output Command still `running` in the World, and none with a text voice, which has nothing to wait for. A voice that never reports the end delays the countdown by 30 seconds at most.

### Building the Commands

```python
def build_commands(
    world: World,
    drawer: Drawer,
    *,
    generate: Callable[[str], GeneratedDrawing],
    grace_seconds: int = 20,
    voice_busy: Callable[[], bool] | None = None,
) -> list[Callable[..., Any]]
```

- The Commands are closures over `world`, `drawer` and `generate`, so their signatures carry only real game arguments. Neither the World nor the Drawer reaches the tool schema.
- The session constructs the single `Drawer` and passes it in, so the board can subscribe to the same instance ([session.md](session.md)).
- `generate` is the blocking concept-to-points function ([drawing.md](drawing.md)), already bound to its settings by the session. `draw_item` runs it in a worker thread so the loop is not stalled. It is a parameter so the fast tests pass a fake and never touch the network.
- `voice_busy` says whether the host's voice is still speaking; the countdown waits for it ("The countdown starts once heard", above). `None`, there is no voice to wait for.
- The grace-stop `asyncio.Event` and the drawing-turn counter are private to the closure.
- The list is returned in registration order.

`commands.py` and `world.py` are the only modules that write the game's World entries.

### Failure of the generator

`draw_item` catches a failure of `generate` (no network, no token, no traceable outline after its retries) and returns it as a sentence, leaving the drawing payload unset. The host can then pick another item or tell the players. The round stays in `choosing`.

## Open questions

- **Splitting the module.** Round Commands and drawing Commands share one closure because `end_round` and `start_round` reach into both. Split only if the module grows unwieldy.
- **Stopping at session end.** When a session is stopped mid-round, WICA cancels the running Commands as it closes. Whether the Commands need a teardown of their own beyond that is for the plan to confirm ([session.md](session.md), "Teardown").
