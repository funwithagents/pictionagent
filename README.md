# Pictionagent

A draw-and-guess game hosted by an AI agent. The players pick a category; the host secretly picks something in it, draws it line by line, judges the guesses, and runs the rounds from start to finish.

The same game runs in four setups, chosen by what the config file activates:

| Setup | What it is | Example config |
|---|---|---|
| **Computer, typed** | Type your guesses; read the host's lines on the page | `config.computer.example.json` |
| **Computer, spoken** | Speak your guesses; the host talks back through the speakers | `config.computer-voice.example.json` |
| **Reachy Mini** | The host is a Reachy Mini robot (or its simulator): it talks, moves and sees you | `config.reachy.example.json` |
| **Nao** | The host is a Nao (or its simulator, naoqi-sim, in Docker): it talks, moves and sees you | `config.nao.example.json` |

The page opens on the **Game** tab: the drawing as large as the window, and once the round is over, the picture it was traced from beside it. The **Control** tab holds the conversation with the host, the robot's view and the debug panels (which show the secret).

When the host hears you, the page has a **Mute microphone** button: while muted, nothing you say reaches the host, and typing still works.

It is built on [WICA](https://github.com/funwithagents/wica-framework), and on [WICA Interaction](https://github.com/funwithagents/wica-interaction)'s bodies and capabilities (the voices, the microphone, the robot): the game is one more capability, added next to them.

## Install

```
uv sync --dev
```

The dev group installs everything the example configs use. To install only what one setup needs, pick the extras: `audio-processing` for the computer's echo cancellation, `reachy` (and `reachy-sim` for the simulator) for the Reachy Mini, `naoqi` (and `naoqi-sim` for its simulator) for a Nao, plus one extra per provider your config names (`wica-huggingface-hub`, `asr-mlx-audio`, `asr-silero`, `tts-phonon`…).

## Configure

Copy an example to a git-ignored `*.local.json` next to it and adapt it:

```
cp config.computer.example.json config.computer.local.json
```

A config has two sections: `game`, the game's own settings (categories, the countdown after a drawing, the drawing's pace), and `wica_interaction`, a [WICA Interaction config](https://github.com/funwithagents/wica-interaction/blob/main/docs/reference/configuration.md): the agent, the body, and what is activated (the body's voice, the robot's emotions and the people it sees, `hearing` for spoken guesses).

Keys are never written in the file: each block names the environment variable holding its key. The examples need one, `WICA_HF_TOKEN`, a Hugging Face token used both by the host's model and to generate the drawings.

The host's character is `prompts/host.md`: edit it, or point `wica_interaction.persona_file` at another file, to change who the host is.

A robot also has its own part of the persona, named by its body's definition (`"persona_file"` next to its `type`): `prompts/reachy.md` says what the body is and how it celebrates a right guess with its own emotions, `prompts/naoqi.md` the same for a Nao with its reactions. Another robot gets a file of its own; the app has no code for any one body.

The Nao example runs a simulated Nao v6 in naoqi-sim, which needs Docker and the simulator's images (`uv run naoqi-sim fetch-and-build-images --naoqi 2.8`, once); it hears your microphone and sees you through your webcam. For a real Nao, set its bridge's `backend` to `"real"` and `robot.ip` to its address.

## Play

```
uv run pictionagent --config config.computer.local.json
```

Open the address it prints. Say hello in the text box (or out loud) and follow the host.

## For developers

The design lives in [specs/](specs/_index.md), one spec per concept, and the implementation plans in [plans/](plans/_index.md). [AGENTS.md](AGENTS.md) is the operating manual: where things live, how to keep specs and plans honest, and the commands to lint, type-check and test.
