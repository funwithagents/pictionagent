---
code:
  - src/pictionagent/controller.py
tests:
  - tests/test_controller.py
  - tests/host.py
---

# Session

**Status:** Implemented

## Purpose

How a config becomes a running game and how it is taken down again. A **session** is one run of the agent with its body, its speech input and its game, on an event loop of its own. There is one session per process: the app loads its config, builds the session, serves the page, and tears the session down when the process stops.

`controller.py` holds the `GameController`: the one object that owns a session and the only thing the page talks to. It contains no Gradio.

This is Pictionagent's own lifecycle. It is written against WICA Interaction's `Embodiment` protocol and uses its embodiments and its ASR bridge, but none of its lifecycle code.

## Decided

### The controller

```python
class GameController:
    def __init__(self, config: PictionagentConfig, *, ...) -> None   # builds; starts nothing
    @classmethod
    def degraded(cls, message: str) -> GameController               # no session, one banner line

    def start(self) -> None
    def close(self) -> None

    def submit_utterance(self, text: str) -> None
    def snapshot(self) -> GameView
    def body_view(self) -> BodyView | None

    capabilities: Capabilities
    transcript: TranscriptLog          # WICA's presenters, for the page to mount
    reactions: ReactionLog
    world: World | None                # for WICA's World-state debug panel
```

Three rules shape it:

- **Synchronous verbs.** The session lives on a background loop; every method is a plain call that the page's handlers and the tests make from any thread.
- **One snapshot.** Everything the game page shows of the session, apart from WICA's own panels, is in the frozen `GameView` that `snapshot()` returns ([page.md](page.md)). The page reads no other attribute of the session's parts.
- **Build, then start.** The constructor builds and wires the whole session and starts nothing, so a test can inspect a built session that is not listening.

### Build

The constructor works in this order. Each step that can fail on a missing key, extra or device is caught into the controller's `missing` lines; the build never raises for those.

1. **The loop.** A fresh event loop on a daemon thread. WICA gives no access to a loop it creates, so the controller owns one and hands it to WICA: the body's coroutines, the ASR engine and the agent must share it.
2. **The body.** From `config.body`: a `ReachyEmbodiment`, or a `ComputerEmbodiment`, with or without a voice. It is entered on the loop. If the robot cannot be entered, the reason goes to `missing` and the computer is entered instead, without a voice, so the game stays playable by typing. Only if the computer itself cannot be entered does the session go on with no body. After a successful enter, the body's own `missing` lines are added.
3. **The ASR engine**, when the config has an `asr` section. It reads the body's `mic`, or opens the default device itself when the body supplies none (the computer without audio processing). Constructing it is where speech input can fail, so it comes before the persona.
4. **Capabilities**, from what came up so far ([capabilities.md](capabilities.md)).
5. **The persona**, assembled from the host's character file, the capabilities, the grace duration and the body's addendum ([persona.md](persona.md)), and set on the WICA config as an inline system prompt.
6. **The agent**: `Wica.init(config, loop=loop)`. A missing key, an unreadable character file or a missing provider extra goes to `missing` and leaves the session without an agent.
7. **The World**: `register_world`, then the body's inputs, each entry registered as the body declares it, each input given a `deliver` that writes only its own keys and only while the agent runs.
8. **The drawing**: one `Drawer` at the configured pace, and the `GameBoard` subscribed to it and to the World ([page.md](page.md)).
9. **The ASR bridge**, around the engine of step 3. It delivers each closed segment to `player_utterance` and keeps the partial text for the page. It is built after the agent because its delivery needs the World. Its dictation Commands are not used.
10. **WICA's presenters**, the transcript and the reaction log, built over the agent with the game's display hook ([page.md](page.md)), so they see the first reaction.
11. **Wiring**, below.

### Wiring

Onto the agent, before it starts:

- **The output.** The body's `voice`: the robot's, the computer's spoken one, or, on a computer with no `tts` section, its text-only `say`. With no body at all, WICA Interaction's `TextVoice.say`. Setting it teaches the model the `<say>` tag.
- **The game's Commands**, from `build_commands(world, drawer, generate=...)` ([commands.md](commands.md)). `generate` is `generate_points` bound to the token read from the variable the config names and to `n_points`.
- **The body's Commands**, whatever `commands()` returns.

### Start

`start()`:

1. Start the agent.
2. `seed_world` with the configured categories.
3. Start the ASR bridge.
4. Start each of the body's inputs with its `deliver`. One that fails to start is logged and stays silent.

Nothing is started without an agent: there is nothing to deliver to.

### The player's utterance

`submit_utterance(text)` is the typed path: it strips the text, ignores an empty line, and writes `player_utterance`. The ASR bridge's closed segments write the same entry, including an empty one. Both are dropped while the agent is not running.

### Without a voice

On the computer with no `tts` section, the output Command is WICA Interaction's text-only `say`: it reads the tag to its end and returns `"OK"`, or an error for an empty tag, makes no sound and holds no state. The host's words reach the page the way spoken words do: through the agent's record of the output Command, which the transcript shows ([page.md](page.md)).

So the model always speaks through `<say>`, in every setup, and its text outside the tag is always private.

### Close

`close()`, each step isolated and bounded by a timeout so that one failure cannot strand the rest:

1. Close the agent. This cancels its running Commands, so a drawing or a countdown in flight ends here.
2. Stop the body's inputs, while the body is still up.
3. Stop the ASR bridge, if it runs.
4. Exit the body.
5. Stop the loop.

It is safe on a controller that was never started, and on a degraded one. Closing the agent is enough to end a drawing or a countdown in flight: WICA stops the agent before the World and cancels its running Commands, so the Commands need no shutdown hook of their own.

The ASR engine is constructed before the agent, with no reference to it; only the bridge around it needs the World, and it is built after. So the persona is told whether the players are heard from what actually came up.

### Degraded sessions

| What failed | The session |
|---|---|
| The config file | `GameController.degraded(message)`: no session at all; the page opens with the message |
| The robot | Runs on the computer, without a voice: typing, no robot Commands |
| The ASR engine | Runs without speech: typing only |
| The voice inside the body | Runs; each line is answered with the voice's error; the players read the lines on the page |
| The agent | Opens with no game: the page shows the banner and the canvas, and nothing answers |

### Test seams

The constructor takes the body factory, the ASR engine factory and the `generate` function as keyword arguments. The fast tests drive a whole round through the controller's public verbs over a fake body, a fake engine and a fake generator, and assert on `snapshot()`.

The host in those tests is WICA's fake model made reactive (`tests/host.py`): instead of replaying a fixed script, one step per reasoning call, it decides each step from the game's state, one move at a time. How many reasoning calls a round takes depends on how wakes coalesce, so a fixed script would drift; a reactive host plays the same round whatever the timing.

## Open questions

- **Start and stop from the page.** One session per process means a config change needs a relaunch. A session the page starts and stops, with the config edited on the page, is deferred; it would add a cycle object above the controller without changing it.
