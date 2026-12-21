---
code:
  - src/pictionagent/app/controller.py
tests:
  - tests/app/test_controller.py
  - tests/host.py
---

# Session

**Status:** Implemented

## Purpose

How a config becomes a running game and how it is taken down again. A **session** is one run of the agent with its body, its capabilities and its game, on an event loop of its own. There is one session per process: the app loads its config, builds the session, serves the page, and tears the session down when the process stops.

The assembly is WICA Interaction's `Session` (its `specs/session.md`): it enters a body, builds the agent, adds capabilities (each one's World entries, Commands, guards, prompt section, voice and producer, wired as it is added, a refused one costing only itself), starts and closes them, on a loop it owns. `controller.py` holds the `GameController`, which builds a `Session` from the config with the game as one of its capabilities, and is the only thing the page talks to. It contains no Gradio.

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
    def set_muted(self, muted: bool) -> None
    def snapshot(self) -> GameView
    def body_view(self) -> BodyView | None

    session: Session | None            # WICA Interaction's session; None when degraded
    game: GameCapability | None        # None without an agent
    hears_speech: bool                 # `hearing` was added
    body: str | None                   # the entered body's type name (`computer`, `reachy`…); None without one
    transcript: TranscriptLog | None   # WICA's presenters, for the page to mount
    reactions: ReactionLog | None
    world: World | None                # for WICA's World-state debug panel
    missing: list[str]
```

Three rules shape it:

- **Synchronous verbs.** The session lives on a background loop; every method is a plain call that the page's handlers and the tests make from any thread.
- **One snapshot.** Everything the game page shows of the session, apart from WICA's own panels, is in the frozen `GameView` that `snapshot()` returns ([page.md](page.md)).
- **Build, then start.** The constructor builds and wires the whole session and starts nothing, so a test can inspect a built session that is not listening.

### Build

The constructor works in this order. Each step that can fail on a missing key, extra or device is one line of the session's `missing`; the build never raises for those.

Steps 1 to 4 are WICA Interaction's own build of what a config describes, `Session.from_config(config.wica_interaction, embodiment=…)`: the game does not copy it.

1. **The session**, which owns the loop.
2. **The body** the config describes, of whatever type WICA Interaction offers (the computer, a Reachy Mini, a NAOqi robot), constructed through its class and entered on the loop, once each activated definition's class has prepared it (what must happen on this thread before a body is entered). If the robot cannot be entered, its reason is a line, that session is closed, and one is built from the config's fallback ([configuration.md](configuration.md), "The fallback"), the first one's lines kept: the computer, without a voice, so the game stays playable by typing. Only if the computer itself cannot be entered does the session go on with no body.
3. **The capabilities of the config**: the body's activated ones, then each activated definition (`hearing`, a `speech` on the computer), each over the device of the body it needs. A capability that fails to build (a recogniser's key unset) is a line, the rest up.
4. **The agent**: the persona files read (the character, then the body's part when the body's definition names one, [persona.md](persona.md), "The body's part"), then the agent built. A missing key, an unreadable persona file or a missing provider extra is a line, and the session goes on without an agent: the page opens with the banner, and nothing answers.
5. **Adding** what the game brings, after what the config named, in the order of the prompt ([persona.md](persona.md), "The prompt"):
   1. (already added by step 3: the body's capabilities, each section named `<body>.<capability>`, then the definitions);
   2. without a spoken voice (no capability added a voice), the **text voice**, a capability of the game's app: WICA Interaction's `TextVoice.say` as the output and `speaking_text.md` as its section ([persona.md](persona.md), "The text voice");
   3. **the game**, `GameCapability` ([capability.md](capability.md)), with its `Setup` read from what was added: `spoken` (a `speech` capability has the voice, the body's own or one the config defines), `hears_speech` (`hearing` is there), `perceives` (a `people` is there), `follows` (a `tracking` is there). It is given no Command of another capability. With a spoken voice it is handed `voice_busy`, a call of the agent's output Command still `running` in the World, which the countdown waits for ([commands.md](commands.md), "The countdown starts once heard"). The drawing token is read here, from the variable the `game` section names; unset, it is a line saying no round can be played until it is;
   4. **the page**, WICA Interaction's `PageCapability` without its fallback voice (the text voice, or a spoken one, is always there), typed text as `typed_input`.

   The controller adds nothing for one body type and decides nothing by it: the celebration of a right guess is the body's part of the persona ([celebrate.md](celebrate.md)). `body` is the entered body's type name, which the page reads only to tell the computer from a robot ([page.md](page.md)).

   Without an agent the game is not built: there is no World for it.
6. **WICA's presenters**, the transcript and the reaction log, built over the agent with the game's display hook and the capabilities' entry labels ([page.md](page.md)), after `mask_secret`, so they see the first reaction with the secret hidden; and the subtitles' `LastLines`.

### Start

`start()` is the session's `start`: the agent, then each capability's producer in the order added, the game's among them (it seeds the World and installs its listeners), `hearing`'s (the recogniser), the robot's people. Nothing starts without an agent.

### What the players say

`submit_utterance(text)` is the typed path: the page's `PageCapability.submit`, which strips the text, ignores an empty line and writes `typed_input`. The recogniser's closed segments write `speech_input`, including an empty one. Both are dropped while the agent is not running ([world.md](world.md), "What the players say").

### Muting the microphone

The players can mute the microphone from the page, talk among themselves, and unmute: nothing said in between reaches the host. `set_muted(muted)` is the verb; `SpeechView.muted` is what the page reads back ([page.md](page.md)).

It is `hearing`'s mic, WICA Interaction's `MutableMic` (its `specs/asr-bridge.md`, "Muting the microphone"): the audio source the recogniser reads, which wraps the body's mic, or opens the configured input device when the body supplies none. While muted, each chunk is replaced by silence of the same length, so the recogniser keeps its connection and unmuting is immediate.

- **Words are discarded, not held back.** What is said while muted is never recognised; unmuting replays nothing.
- **Only hearing is muted.** Typing still works, the host still speaks, the robot still sees the players.
- **It is the session's, not a browser tab's.** Every open page shows the same state. A session starts unmuted.
- **The host is not told.** Muted players are, to the host, silent players.
- **Without `hearing`**, or when the recogniser reads a file, there is nothing to mute and `set_muted` does nothing.

### Close

`close()` is the session's `close`, each step isolated and bounded by a timeout: the agent (which cancels its running Commands, so a drawing or a countdown in flight ends here), each producer in reverse order, then the body, then the loop. It is safe on a controller that was never started, and on a degraded one.

### Degraded sessions

| What failed | The session |
|---|---|
| The config file | `GameController.degraded(message)`: no session at all; the page opens with the message |
| The robot | Runs on the computer, without a voice: typing, no robot Commands, no body's part in the persona |
| The recogniser | Runs without `hearing`: typing only |
| The voice inside the body | Runs; each line is answered with the voice's error; the players read the lines on the page |
| The agent | Opens with no game: the page shows the banner and the canvas, and nothing answers |
| A capability refused when added (a name already held) | Runs without it, one line saying why |

### Test seams

The constructor takes the body factory and the `generate` function as keyword arguments. The fast tests drive a whole round through the controller's public verbs over a fake body, a fake engine and a fake generator, and assert on `snapshot()`; the fake engine comes with the config, whose `hearing` is a subclass of WICA Interaction's class handing its constructor a fake engine factory.

The host in those tests is WICA's fake model made reactive (`tests/host.py`): instead of replaying a fixed script, one step per reasoning call, it decides each step from the game's state, one move at a time. How many reasoning calls a round takes depends on how wakes coalesce, so a fixed script would drift; a reactive host plays the same round whatever the timing.

## Open questions

- **Starting muted.** A config key to start a session muted, for a noisy room, is not there; to add if wanted.
- **Start and stop from the page.** One session per process means a config change needs a relaunch. A session the page starts and stops is deferred.
- **Dictation.** `hearing` brings WICA Interaction's dictation Commands and their section; the game has no use for them, and they cost a few lines of the prompt. Leaving them out would need `hearing` to offer it.
