# Pictionagent

A draw-and-guess game hosted by an AI agent. The players pick a category; the host secretly picks something in it, draws it line by line, judges the guesses, and runs the rounds from start to finish.

The same game runs in three setups, chosen by which sections the config file has:

| Setup | What it is | Example config |
|---|---|---|
| **Computer, typed** | Type your guesses; read the host's lines on the page | `config.computer.example.json` |
| **Computer, spoken** | Speak your guesses; the host talks back through the speakers | `config.computer-voice.example.json` |
| **Reachy Mini** | The host is a Reachy Mini robot (or its simulator): it talks, moves and sees you | `config.reachy.example.json` |

The page opens on the **Game** tab: the drawing as large as the window, and once the round is over, the picture it was traced from beside it. The **Control** tab holds the conversation with the host, the robot's view and the debug panels (which show the secret).

When the host hears you, the page has a **Mute microphone** button: while muted, nothing you say reaches the host, and typing still works.

It is built on [WICA](https://github.com/funwithagents/wica-framework), and on [WICA Interaction](https://github.com/funwithagents/wica-interaction) for the voices, the microphone and the robot.

## Install

```
uv sync --dev
```

The dev group installs everything the example configs use. To install only what one setup needs, pick the extras: `voice` and `audio-processing` for the computer, `reachy` (and `reachy-sim` for the simulator) for the robot, plus one extra per provider your config names (`wica-huggingface-hub`, `asr-mlx-audio`, `asr-silero`, `tts-phonon`…).

## Configure

Copy an example to a git-ignored `*.local.json` next to it and adapt it:

```
cp config.computer.example.json config.computer.local.json
```

Keys are never written in the file: each section names the environment variable holding its key. The examples need one, `WICA_HF_TOKEN`, a Hugging Face token used both by the host's model and to generate the drawings.

The host's character is `prompts/host.md`: edit it, or point `wica.agent.system_prompt_file` at another file, to change who the host is. The game's own settings (categories, the countdown after a drawing, the drawing's pace) are in the `game` section.

## Play

```
uv run pictionagent --config config.computer.local.json
```

Open the address it prints. Say hello in the text box (or out loud) and follow the host.

## For developers

The design lives in [specs/](specs/_index.md), one spec per concept, and the implementation plans in [plans/](plans/_index.md). [AGENTS.md](AGENTS.md) is the operating manual: where things live, how to keep specs and plans honest, and the commands to lint, type-check and test.
