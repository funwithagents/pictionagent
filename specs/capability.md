---
code:
  - src/pictionagent/capabilities/game/capability.py
  - src/pictionagent/capabilities/game/instructions.py
tests:
  - tests/capabilities/game/test_capability.py
---

# The game as a capability

**Status:** Implemented

## Purpose

WICA Interaction offers bodies, capabilities and a session that puts them around a WICA agent. A **capability** there is a package of what the agent needs for one thing: World entries, Commands, the instructions that teach them, response guards, and a producer that keeps its entries current. It is an object of WICA Interaction's class `Capability`, or of a subclass whose constructor builds its parts.

The game is one such capability, `GameCapability`, in `capabilities/game/capability.py`, a package of its own that imports nothing of the app ([project.md](project.md), "Layout"). The session ([session.md](session.md)) adds it next to the body's capabilities, `hearing` and the page, built in code once the agent exists, since the game's Commands read and write the World. Everything the game is (its World entries, its Commands, its guard, its rules, the board) is in it; everything else the host has (its voice, its ears, a robot's emotions) is another capability's, and the celebration on a right guess is the body's part of the persona ([celebrate.md](celebrate.md)). The game knows no other capability: what it says of them is chosen by the `Setup` (below), and it calls none of their Commands.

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
| `commands` | `build_commands(world, drawer, generate=…, grace_seconds=…, voice_busy=…)` ([commands.md](commands.md)) |
| `guards` | `announced_drawing()` ([commands.md](commands.md)) |
| `instructions` | The game's section of the host's prompt ([persona.md](persona.md)): the game rules, and the fragments the session's `setup` calls for |
| `producer` | `GameProducer` (below) |

None of the game's entries triggers the agent: what the players say reaches it through `hearing`'s `speech_input` and the page's `typed_input` ([world.md](world.md), "What the players say"). The game sets no `type_name`: it is built in code by the session, never from a config definition, since its constructor needs the World.

### The setup

```python
@dataclass(frozen=True)
class Setup:  # in instructions.py, which it is read by
    spoken: bool  # the host's voice is a spoken one (a `speech` capability's)
    hears_speech: bool  # `hearing` is there: the players may speak
    perceives: bool  # the body sees the players (a `people`)
    follows: bool  # the body can follow one with its head (a `tracking`)
```

What the game must know of the rest of the session to teach its own rules truthfully. The session fills it from the capabilities it already holds when it builds the game ([session.md](session.md), "Build"), never from the config: a robot that could not be entered, or a recogniser that failed, is not described. It names no body type: what the game says of a body follows what the body gives, so a Reachy Mini and a Nao that both see people are taught the same.

### The producer

`GameProducer` is what the game runs while the agent runs. WICA's World accepts a write only while the agent runs, and a listener only on a registered key, so both wait for `start`:

- **`start(deliver)`** writes `categories` and the first `game_phase` through `deliver`, installs the listener that re-derives `game_phase` on each of its five inputs ([world.md](world.md), "Deriving `game_phase`"), writing it through `deliver`, and has the board follow the World.
- **`stop()`** removes the listeners.

The producer takes the board as optional, so a test can run the World's derivation alone.

### The celebration

Not the game's. A body celebrates with its own expressive Command, as the body's part of the persona teaches ([celebrate.md](celebrate.md)). The game's rules say only what the round needs on a right guess (stop, say so, end the round); how a body reacts first is said by that body's part ([game.md](game.md), "The game does not order the host's body"). The game takes no Command of a body, and the `Setup` has no `robot`.

## Testing

`tests/test_capability.py`, over WICA's real agent and World on WICA's fake model, the capability added to a WICA Interaction `Session`:

- its entries are registered as declared, the internal ones absent from the prompt;
- once the session starts, `categories` and `game_phase` are seeded, and a Command's write re-derives the phase;
- it holds no Command of a body, whatever the setup;
- its instructions follow the setup ([persona.md](persona.md), "Testing").

Whole rounds through it are played in `tests/test_controller.py` ([session.md](session.md)).

## Open questions

- **A config definition of the game.** The game defined by a config, with `type_name = "game"`, its `game` section as a definition, and found by entry point, so any WICA Interaction app activates it: the next step of moving the game out of its app. It needs WICA Interaction to hand a capability the World when it is built, its Commands reading and writing it.
- **What the `Setup` still says.** `spoken`, `hears_speech`, `perceives` and `follows` remain. Whether they become optional requirements with the section rewritten when the set changes, or one wording that holds either way, is to settle before the game is activated at runtime.
