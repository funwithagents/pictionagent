---
code:
  - tests-e2e/conftest.py
  - tests-e2e/support.py
  - tests-e2e/player.py
  - tests-e2e/room.py
  - tests-e2e/scenarios.py
  - tests-e2e/configs/computer-typed.json
  - tests-e2e/configs/computer-spoken.json
  - tests-e2e/configs/reachy.json
  - tests-e2e/configs/nao.json
tests:
  - tests-e2e/test_computer_typed.py
  - tests-e2e/test_computer_spoken.py
  - tests-e2e/test_reachy.py
  - tests-e2e/test_nao.py
  - tests-e2e/test_drawing_live.py
---

# End-to-end tier

**Status:** Implemented

## Purpose

This tier plays real rounds of the game with **every module real**: the controller, the agent and its LLM, speech recognition, the voice, the robot software and its simulator. Only the physical devices and the players are replaced. It answers what the fast tier cannot: does the game work once assembled, in each setup a config can produce?

It is the live tier of [testing.md](testing.md): it lives in `tests-e2e/`, is not collected by the default `pytest`, and skips without its keys and devices.

| Tier | What is real | What is replaced |
|---|---|---|
| Fast (`tests/`) | Pictionagent's own code | The LLM (WICA's fake model), every provider, device and body, the drawing generator |
| **End-to-end (this spec)** | **The controller, the LLM, speech recognition, the voice, the robot software and sim** | **The mic, the speaker, the robot's hardware, the players, and in rounds the drawing generator** |

## Decided

### Three setups, the same rounds

The rounds are written once and played on each setup a config can produce:

| Setup | Config | The player's line reaches the host by | Needs |
|---|---|---|---|
| **Computer, typed** | the computer, nothing activated | `submit_utterance`, as the page's text box does | The LLM key |
| **Computer, spoken** | the computer with `speech`, its audio processing, and `hearing` | Speech, through a virtual audio cable into the mic | The LLM and speech-recognition keys, the cable |
| **Reachy** | the robot with its four capabilities, and `hearing` | Speech, through the cable into the simulated robot's mic | The same, plus the MuJoCo simulator |
| **Nao** | a NAOqi robot with its four capabilities (`touch` left off), and `hearing` | Speech, synthesized here and played into the simulated robot's own microphone (naoqi-sim's fake audio source): no cable | The LLM and speech-recognition keys, Docker and naoqi-sim's images |

The typed setup has no device and one key, so it runs anywhere. The other two follow WICA Interaction's own end-to-end tier, on the same machine setup. On macOS the robot's simulator runs with its viewer (`REACHY_MINI_E2E_SIM_VIEWER=1`, an unlocked GUI session): a headless sim renders no camera there, so the robot could not see the player. Its rounds are marked `requires("camera", "props:face")` and skip, saying which, without them.

### The providers

One fixed set, the one WICA Interaction's tier uses, so that a machine set up for one runs the other:

- **The LLM:** Claude Haiku 5.5 (`anthropic`, `claude-haiku-5-5`), key in `WICA_ANTHROPIC_API_KEY`.
- **Speech recognition:** Deepgram Flux (`deepgram-v2`), key in `DEEPGRAM_API_KEY`.
- **The voices:** phonon, a local model with no key, for the host and for the player, with two different voices so a transcript tells them apart.
- **Everything is in English.**

### The configs

One committed config per setup in `tests-e2e/configs/`, in the app's shape (`game` and `wica_interaction`). Each is loaded through `PictionagentConfig.from_json_file`, so a config the app would refuse fails the tier at its first step. The fixture fills in what the run controls: the device names, and the robot's connection to the simulator.

The `game` section is set for testing, with no test-only prompt:

| Field | Value | Why |
|---|---|---|
| `categories` | `["Animals"]` | The host cannot spend turns on the choice, and the items are common words that speech recognition hears well |
| `segment_delay_ms` | 500 ms for the typed setup, 1250 ms for the spoken ones: the 24-segment drawing lasts 12 s or 30 s | A guess and the host's reaction must fit inside the drawing; a spoken one also needs its speech and its recognition |
| `grace_seconds` | `3` | The time-out round should not wait ten seconds |

### The drawing

- **In the rounds, the generator is replaced** by a fixed drawing, through the controller's `generate` seam: a known polygon and a small stand-in image. Rounds are then fast and stable, and the test knows exactly which segments to expect.
- **Once, it is real:** `test_drawing_live.py` generates a drawing for a concept through Hugging Face and checks the points and the image, then plays it on a `Drawer`. It needs `PICTIONAGENT_HF_TOKEN` and skips without it.

### The player

`tests-e2e/player.py` is a scripted player, one per setup behind the same interface:

- **`say(text)`** sends one line: typed in the typed setup, spoken into the cable in the other two, returning when the line has been delivered or played.
- **`secret()`** reads the secret item from the controller's World. The player is not trying to guess: it knows the answer, and says a right or a wrong guess at the moment the scenario chooses. The tier tests the game, not guessing.

Lines are full sentences ("I think it is a giraffe"), since short utterances are recognised poorly.

**Every line starts from a quiet host.** WICA keeps an input that arrives while a reaction is in flight for a follow-up step, which would answer it late and blur which step answered what. So before each line the player waits for the harness's `ready` (no reaction in flight), and for the host not to be speaking, both held for half a second: the end of the host's speech can wake a step (a `<next>` note), and half a second is longer than WICA's coalescing window, so such a step has started, and shows, by then. The harness's `idle` is not used: it also waits for running Commands, and the drawing and the countdown run for the whole round, when guessing is the point.

**A dropped line is said again.** A spoken line still takes seconds to say and to recognise, and the drawing finishing or the countdown expiring can wake the host meanwhile, as with a real player. The harness records whether the utterance was observed by a reaction or dropped; a dropped one is said again, up to three times, and each drop is noted in the run's report.

### The room

For the two spoken setups, `tests-e2e/room.py` is what stands between the app and the player: one process that speaks the player's lines into the virtual cable with its own voice and, on the computer, plays the host's voice back into the cable, delayed and quieter, as a laptop's speaker reaches its mic. The simulated robot has no echo.

It is adapted from WICA Interaction's tier, whose `room.py` is test code and not an importable package. The devices are named by the same four environment variables as there (`WICA_E2E_MIC_DEVICE`, `WICA_E2E_PERSON_VOICE_DEVICE`, `WICA_E2E_SPEAKER_DEVICE`, `WICA_E2E_ECHO_DEVICE`).

### The rounds

Three scenarios, each on a freshly built controller, written once in `scenarios.py`:

| Scenario | The player | Expected |
|---|---|---|
| **Guessed** | Asks to play; once the drawing runs, says the secret | The drawing stops before its last segment; `round_outcome` is `guessed`; the reveal shows the item and the image; on the robot, its expressive Command (`play_emotion` on the Reachy Mini) comes before `end_round`, as its part of the persona teaches ([celebrate.md](celebrate.md)) |
| **Revealed** | Asks to play; says one wrong guess; then stays quiet | Every segment is drawn; the countdown runs; `round_outcome` is `revealed`; the reveal shows the item and the image |
| **Cancelled** | Asks to play; once the drawing runs, asks to stop | `round_outcome` is `cancelled`; the reveal shows the item |

**Opening a round.** The first line names the category and asks the host to start drawing. A live model may still answer with a plain line and then wait, so the player nudges up to three times before the scenario fails.

**What every scenario also asserts:**

- **The phases are walked in order**, from the Commands the host issued: `draw_item`, then `start_grace_period` in the revealed round, then `end_round` with the expected outcome.
- **The drawing is the fixed one:** the segments on the board are a prefix of the expected polygon, the whole of it in the revealed round.
- **The secret is redacted until the end:** before the round is resolved, `snapshot().round.reveal` is `None` and the conversation shows `draw_item` with its argument hidden; after, the reveal carries the item the World holds.
- **Nothing was missing:** the controller's `missing` lines are empty at start.
- **WICA's own checks pass** over the run: no failed reaction, no cancel colliding with a running action.

**What the host said is never listened to.** The host's lines are read from the content of its output Command, as text. No test runs speech recognition on the host's voice: the voice is played for real, so a failure of the voice shows as a failed Command, but what it sounded like is the voice library's own tests' concern. Speech recognition runs in one direction only, inside the app, on the player's voice.

**What is read from where.** Outcomes and the reveal are read through `snapshot()`, as the page reads them. The secret and the Commands issued are read from the World and the agent's events, which the page never does: the test is allowed to know more than the players.

**In the spoken setups**, a scenario first asserts that the player's line reached `speech_input` and then that the host acted on it, as two separate expectations. A recognition failure then shows up as one, and an LLM failure cannot hide it.

**On a robot**, the player first steps in front of it: on the Reachy Mini the harness's first portrait (`face_1`), about 0.65 m from the camera; on the Nao a face prop naoqi-sim's perception detects, 1 m ahead, where the Nao's camera looks whether it crouches or stands. The round starts only once the robot's `person_event` reports the arrival. Whether the host greets the player, follows them with its head or plays an emotion is its own choice, and is not asserted, with one exception: on a right guess the robot plays its expressive Command (`play_emotion` on the Reachy Mini, `play_reaction` on the Nao), after `draw_item` and before `end_round`, since its part of the persona says always ([celebrate.md](celebrate.md)). Whether the emotion played in the simulator is not checked: the moves are what the host chose.

### Assertions and time limits

- Assertions are behavioural: an outcome, an order, a redaction. Never a sentence the host said.
- Time limits are generous and are timeouts: a wait returns as soon as its condition holds.
- A failed run is re-run before it is believed. Retries are not built in, so a report shows every failure.

### Skips and failures

- **A missing prerequisite skips**: a key, a cable device, a simulator capability. A local run with part of the setup passes on what it can run.
- **`WICA_E2E_FAIL_ON_MISSING=1` turns those skips into failures**, for a run where a skip would mean nothing was tested.

### Evidence on failure

A failed scenario writes what is needed to understand it: the conversation as the page would show it, every line the players' inputs carried (`speech_input`, `typed_input`), the Commands issued with their results, and the final `snapshot()`.

### Layout

```
tests-e2e/
  conftest.py        the keys, the devices, one fixture per setup
  support.py         require_env, waits, the fixed drawing, the input log
  player.py          the scripted player, typed, spoken on the cable, or spoken into naoqi-sim
  room.py            the player's voice and the echo, on the cable
  scenarios.py       the three rounds, written once
  configs/           computer-typed.json, computer-spoken.json, reachy.json, nao.json
  test_computer_typed.py    the rounds on the computer, typed
  test_computer_spoken.py   the rounds on the computer, spoken
  test_reachy.py     the rounds on the simulated Reachy Mini
  test_nao.py        the rounds on the simulated Nao
  test_drawing_live.py   the real generator, once
```

Each setup's fixture builds a real `GameController` from its config with only the `generate` seam replaced, asserts nothing is missing, starts it, yields it with its player, and closes it in a `finally`.

**The robot is opted in.** The simulator is a shared resource on a developer's machine, so the robot's fixture runs only with `PICTIONAGENT_E2E_REACHY=1`, and the bridge's pytest plugin, which spawns or borrows the simulator, is loaded only then. Without it the robot's rounds skip, saying so. **So is the Nao**, with `PICTIONAGENT_E2E_NAOQI=1`: naoqi-bridge's harness then starts one naoqi-sim for the run (`NAOQI_E2E_SIM_VERSION`, 2.8 for the example's Nao v6; 2.1, its default, a Nao v5), probes it, and stops it at the end; the rounds need a Nao (a 2.5 sim, a Pepper, skips them), and the sim's fake microphone, camera and face props (`requires_caps`).

## Open questions

- **The secret, heard.** In the spoken setups the winning guess passes through a synthetic voice and speech recognition. An unusual animal may be misheard, and the host may then rightly refuse the guess. The player repeats the guess up to three times; if that proves flaky, the config's category list becomes a short list of unmistakable words.
- **Where it runs.** No continuous integration is set up. The typed setup is cheap enough for every push; the spoken ones cost two paid services per run and need the cable and the simulator.
- **A browser test of the page.** The page's render functions are covered in the fast tier and its wiring is thin; driving it in a real browser is not planned.
- **A real drawing in a round.** One scenario with the real generator would cover the path from the token to the canvas inside a live round. Left out for speed and stability; the live generator test covers the generator alone.
