---
code:
  - src/pictionagent/app/main.py
  - config.computer.example.json
  - config.computer-voice.example.json
  - config.reachy.example.json
  - config.nao.example.json
tests:
  - tests/app/test_main.py
---

# App

**Status:** Implemented

## Purpose

The app as it is launched: the `pictionagent` command, the order in which it stands everything up, and the example configs it ships. Implemented in `app/main.py`, which ties together the config ([configuration.md](configuration.md)), the controller ([session.md](session.md)) and the page ([page.md](page.md)).

There is one app and one command. What the host can do in a run comes from the config file, not from which command was typed.

## Decided

### The command

```
pictionagent --config FILE [--host ADDR] [--port N]
```

`--config` is required and has no default: the committed example configs are templates to copy and adapt, not files to run as they are.

### The lifecycle

`main()` is one short composition:

1. **Load** the config file, `PictionagentConfig.from_json_file` ([configuration.md](configuration.md)).
2. **Build** the `GameController` from it. The body is entered here.
3. **Build the page** over the controller.
4. **Start** the controller.
5. **Launch** the page and serve it until the process is asked to stop.
6. **Close** the controller.

Steps 3 to 5 run inside a `try` whose `finally` is step 6: the build has already entered the body (a robot connection, an audio device), so a failure anywhere after it must still release it.

### Degraded start

A config file that is missing, malformed or breaks a rule raises `ValueError` from the loader. `main()` catches it, builds `GameController.degraded(message)` and serves the page anyway, with the message on the banner. The user reads what is wrong on the page instead of in a traceback.

Everything narrower (a key unset, an extra not installed, a robot that cannot be reached) is not a failure of the launch: the controller comes up with what it could build and the banner lists the rest ([session.md](session.md), "Degraded sessions").

### The example configs

Four templates at the repository root, one per setup — two on the computer, two on a robot — safe to commit because they name keys by environment variable:

| File | Its `wica_interaction` section | The game it gives |
|---|---|---|
| `config.computer.example.json` | the computer, nothing activated | The computer, typed: typed guesses, the host's lines on the page |
| `config.computer-voice.example.json` | the computer with its `speaker` and `audio_processing`, a `speech` definition activated, and `hearing` | The computer, spoken: spoken guesses, a spoken host |
| `config.reachy.example.json` | the robot, `speech`, `robot_control`, `people` and `tracking` activated, and `hearing`; the robot's definition names `prompts/reachy.md`, its part of the persona | The host in a Reachy Mini, celebrating a right guess with its emotions |
| `config.nao.example.json` | a NAOqi robot, `speech`, `robot_control`, `people` and `tracking` activated, and `hearing` over the robot's microphone; its bridge on `sim`, a Nao v6 (NAOqi 2.8) in naoqi-sim hearing the computer's microphone and seeing its webcam; the robot's definition names `prompts/naoqi.md` | The host in a Nao, celebrating a right guess with its reactions. On a real robot: `backend` `"real"` and the robot's `ip` |

A user copies one to a git-ignored `*.local.json` and adapts it. Each names `prompts/host.md` as its `persona_file`, the default character ([persona.md](persona.md)), relative to its own location; a robot's also names its body's part, `prompts/<body>.md` ([persona.md](persona.md), "The body's part").

The examples use the providers of WICA Interaction's own examples, so one machine setup serves both: the agent on Hugging Face (`openai/gpt-oss-120b` through Cerebras), speech recognition with `mlx-audio` (Parakeet, Apple silicon) behind the Silero voice-activity gate, the voice `phonon`. The `game` section names `WICA_HF_TOKEN` as its token variable, so one Hugging Face token serves the agent and the drawings.

`main` takes the function that opens the session and the one that builds the page as keyword arguments: the tests run the whole lifecycle with a fake page that records its launch.

### Logging

The package configures no logging on import. `main()` sets the process's level, as an entry point should.

## Open questions

- **A Setup tab, a config folder, start and stop from the page.** All deferred together ([page.md](page.md), [session.md](session.md)). They would change this spec's command and lifecycle, and nothing below it.
