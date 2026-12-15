---
code:
  - src/pictionagent/capabilities/celebrate/capability.py
  - src/pictionagent/capabilities/celebrate/celebrate.md
tests:
  - tests/capabilities/celebrate/test_capability.py
---

# The celebration

**Status:** Implemented

## Purpose

On a right guess, the robot host plays a short, happy emotion before it says a word. That is `celebrate`, a Command that needs a body able to play emotions, and is pointless without one.

`celebrate` is therefore a WICA Interaction capability of its own, **bound to the robot**: a capability a package adds to a body whose code it does not own, written for that body type, reading its public surface, and leaving with it (WICA Interaction's `specs/capability.md`, "Capabilities bound to a body"). The game stays body-agnostic: it neither calls the body nor another capability's Command, and on a body with no `celebrate` it has nothing to celebrate with. A Nao, a later body, would get a `celebrate` of its own without the game changing.

It replaces the game's `celebrate` built over the robot's `play_emotion` found by name ([commands.md](commands.md)), and the paragraphs of the game's robot fragment that only applied when it existed ([persona.md](persona.md)).

## Decided

### The class

```python
# src/pictionagent/capabilities/celebrate/capability.py
class EmotionPlayer(Protocol):
    async def play_emotion(self, name: str) -> object: ...  # raises when it cannot play


class CelebrateCapability(Capability):
    embodiment = "reachy"  # the body type it is written for

    def __init__(
        self,
        player: EmotionPlayer,  # the robot's bridge
        emotions: Sequence[str],  # the names it picks from, at least one
        *,
        name: str = "celebrate",
    ) -> None: ...
```

| Field of `Capability` | What it gives |
|---|---|
| `name` | `"celebrate"` |
| `commands` | `celebrate()` ("The Command", below) |
| `instructions` | `celebrate.md`, packaged next to it ("Its section", below) |
| `requires` | `("robot_control",)` |

No entry, no guard, no producer, no output.

- **It plays through the robot's bridge**, the body's public surface, typed by the protocol it needs rather than by the bridge's class: the package imports nothing of the robot's libraries, so it imports on a base install, and a test hands it a fake player.
- **It sets no `type_name` in this step.** The app builds it in code (below). Being defined by a config, with `type_name`, `parse` and `from_definition`, and given the bridge through `BuildContext.embodiment_of`, is the next step of moving the game out of its app.

### The Command

`celebrate()` takes no argument: it plays one emotion picked among `emotions` through the player, and completes when the emotion has played, which wakes the host for its words.

- **Why a Command of its own.** With `play_emotion` alone the host chose a happy emotion from the whole library at each right guess: one more thing to decide in the turn that must be quick, and a choice that could land on a long one (the library's dances last 17 seconds) while the players wait for the answer. The list keeps to happy emotions under 3.5 seconds.
- **Never the same twice in a row**, when the list gives a choice.
- **A name the player refuses is skipped for the next one.** When none plays, the reply says why, from the last refusal (the motors off, say), and the host can act on it with `robot_control`'s Commands.
- **It never raises.** A failure is the reply the host reads, as for every Command of the robot.
- Its description says what it does and that it completes once the emotion has played.

### It requires `robot_control`

`celebrate` plays through the bridge, not through `play_emotion`, so it would run without `robot_control`. It requires it all the same, because its section is about the robot's emotions as a whole in the game: it keeps `play_emotion` for the round's other moments, and forbids speaking while an emotion plays. That text names `play_emotion` and relies on "How you move"; it must not reach a host that lacks them. Requiring `robot_control` keeps the rule of the game's prompt: never a Command the session does not have.

### Its section

`celebrate.md` is what the game's robot fragment held between `<!-- if acts -->` and `<!-- end -->`, now the section of the capability it describes, under its own heading:

- **Celebrate every right guess.** When a player guesses the item, call `celebrate` before saying a word about it.
- **Other moments, sparingly.** `play_emotion` only for the round's other real moments (the reveal when time runs out, a very near miss), once or twice a round at most; never on an ordinary wrong guess.
- **One body: never collide, act in order.** Never speak and play an emotion in the same turn, never two emotions at once; finishing speaking gives no turn by itself, so what follows goes in a next note.
- **A right guess in two turns.** First: stop what is running and call `celebrate`, without a word. Next, once it has completed: say the guess is right and call `end_round("guessed")`.

It names the game's Commands (`end_round`, `stop_drawing`, `stop_grace_period`). That is acceptable while the app always adds the game with it; a `celebrate` activated without the game (activation at runtime) is the open question below. Like every fragment, it never names the syntax of speech or of a next note, which WICA's runtime primer teaches.

### Who builds it, in this step

The app's controller ([session.md](session.md), "Build"), once WICA Interaction has built the session from the config:

- only when the entered body is the robot and the robot's `robot_control` was added, so a config that leaves the emotions off has no `celebrate` and no banner line about it;
- over the entered body's `bridge`, with the `game` section's `celebration_emotions` ([configuration.md](configuration.md)), which move to `celebrate`'s own settings once a config defines it;
- added to the body with `add_capability`, so the body holds it and it leaves with the body, then to the session, its section after the body's capabilities' and `hearing`'s, before the game's ([persona.md](persona.md), "The prompt").

On the computer, and on the robot's fallback to the computer, there is no `celebrate`.

### The package

`src/pictionagent/capabilities/celebrate/`, its section packaged with it. It imports nothing of the game (`pictionagent.capabilities.game`), nothing of the app (`pictionagent.app`), and nothing of the robot's libraries ([project.md](project.md), "Layout").

## Testing

`tests/capabilities/celebrate/test_capability.py`, over a fake player:

- `celebrate` plays one of the configured emotions and replies that it celebrated;
- two calls in a row never play the same emotion when there is a choice;
- a refused name is skipped for the next; when every name is refused, the reply carries the last reason, and nothing raises;
- added to a WICA Interaction `Session` without `robot_control`, it is refused with `celebrate: needs robot_control`; with it, its section is in the prompt.

Whole rounds on a fake robot body celebrate through it in `tests/app/test_controller.py` ([session.md](session.md)).

## Open questions

- **`celebrate` without the game.** Once capabilities are activated at runtime, the robot could keep `celebrate` while the game is off, with a section naming the game's Commands. Either its section stops naming them (the game's rules then say what follows a celebration), or it requires the game. To settle with activation at runtime.
