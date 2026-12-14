---
code:
  - src/pictionagent/capability.py
  - src/pictionagent/persona.py
tests:
  - tests/test_capability.py
---

# The game as a capability

**Status:** Implemented

## Purpose

WICA Interaction offers bodies, capabilities and a session that puts them around a WICA agent. A **capability** there is a package of what the agent needs for one thing: World entries, Commands, the instructions that teach them, response guards, and a producer that keeps its entries current. It is an object of WICA Interaction's class `Capability`, or of a subclass whose constructor builds its parts.

The game is one such capability, `GameCapability`, in `capability.py`. The session ([session.md](session.md)) adds it next to the body's capabilities, `hearing` and the page, built in code once the agent exists, since the game's Commands read and write the World. Everything the game is (its World entries, its Commands, its guard, its rules, the board) is in it; everything else the host has (its voice, its ears, a robot's emotions) is another capability's.

## Decided

### The class

```python
class GameCapability(Capability):
    def __init__(
        self,
        world: World,
        drawer: Drawer,
        *,
        generate: Generate,
        game: GameConfig,
        setup: Setup,
        play_emotion: PlayEmotion | None = None,
        voice_busy: VoiceBusy
        | None = None,  # whether the host's voice is still speaking
    ) -> None: ...

    drawer: Drawer  # the playback device the page's canvas follows
    board: GameBoard  # what the page shows of the round (page.md)
```

| Field of `Capability` | What the game gives |
|---|---|
| `name` | `"pictionagent"`, which is also the name of its prompt section |
| `entries` | The game's World entries ([world.md](world.md)), declared as WICA Interaction's `InputEntry` records: five shown to the model, six with `include_in_prompt=False` |
| `commands` | `build_commands(world, drawer, generate=…, grace_seconds=…, voice_busy=…)` ([commands.md](commands.md)), then `celebrate` when `play_emotion` is given ("The celebration", below) |
| `guards` | `announced_drawing()` ([commands.md](commands.md)) |
| `instructions` | The game's section of the host's prompt ([persona.md](persona.md)): the game rules, and the fragments the session's `setup` calls for |
| `producer` | `GameProducer` (below) |

None of the game's entries triggers the agent: what the players say reaches it through `hearing`'s `speech_input` and the page's `typed_input` ([world.md](world.md), "What the players say"). The game sets no `type_name`: it is built in code by the session, never from a config definition, since its constructor needs the World.

### The setup

```python
@dataclass(frozen=True)
class Setup:  # in persona.py, which it is read by
    spoken: bool  # the host's voice is a spoken one (a `speech` capability's)
    hears_speech: bool  # `hearing` is there: the players may speak
    robot: bool  # the body is a Reachy Mini
    acts: bool  # the game celebrates: a `play_emotion` is there (the robot's `robot_control`)
    perceives: bool  # the robot sees the players (its `people`)
```

What the game must know of the rest of the session to teach its own rules truthfully. The session fills it from the capabilities it already holds when it builds the game ([session.md](session.md), "Build"), never from the config: a robot that could not be entered, or a recogniser that failed, is not described.

### The producer

`GameProducer` is what the game runs while the agent runs. WICA's World accepts a write only while the agent runs, and a listener only on a registered key, so both wait for `start`:

- **`start(deliver)`** writes `categories` and the first `game_phase` through `deliver`, installs the listener that re-derives `game_phase` on each of its five inputs ([world.md](world.md), "Deriving `game_phase`"), writing it through `deliver`, and has the board follow the World.
- **`stop()`** removes the listeners.

The producer takes the board as optional, so a test can run the World's derivation alone.

### The celebration

On a body that plays emotions, the game adds `celebrate`, built over that body's own `play_emotion` with the configured `celebration_emotions` ([commands.md](commands.md), "The celebration"). The session finds `play_emotion` among the Commands of the capabilities it already holds, by its name, so the game imports nothing of the robot's package and runs on a base install. With no `play_emotion`, there is no `celebrate`, and the rules never name it.

## Testing

`tests/test_capability.py`, over WICA's real agent and World on WICA's fake model, the capability added to a WICA Interaction `Session`:

- its entries are registered as declared, the internal ones absent from the prompt;
- once the session starts, `categories` and `game_phase` are seeded, and a Command's write re-derives the phase;
- `celebrate` is among its Commands with a `play_emotion`, and absent without;
- its instructions follow the setup ([persona.md](persona.md), "Testing").

Whole rounds through it are played in `tests/test_controller.py` ([session.md](session.md)).

## Open questions

- **A config definition of the game.** WICA Interaction's own app could list the game in its config if the game took the World from its build context. Not needed while Pictionagent is the app that runs it.
