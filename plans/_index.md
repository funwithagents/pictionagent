# Implementation plans

Implementation plans for Pictionagent — each plan turns a settled part of a spec (see [specs/_index.md](../specs/_index.md)) into concrete, buildable steps. Plans are ordered by their date-time filename prefix (`YYYYMMDDHHmm_`).

## Plans

<!-- One row per plan, chronological by filename prefix. Keep the Status column in sync with each plan's `**Status:**` line. -->

| Plan | Description | Status |
|---|---|---|
| [202612011120_project-setup-and-configuration.md](202612011120_project-setup-and-configuration.md) | Dependencies, extras and entry point; the config loader and the `game` section | Done |
| [202612011121_game-core.md](202612011121_game-core.md) | The drawing engine, the World entries and the game Commands, on a bare World | Done |
| [202612011122_capabilities-persona-and-text-voice.md](202612011122_capabilities-persona-and-text-voice.md) | The capabilities record, the persona fragments and their assembly, the text voice | Done |
| [202612011123_controller.md](202612011123_controller.md) | The `GameController`, the board and the conversation's display hook; whole rounds over fakes | Done |
| [202612011124_page-and-app.md](202612011124_page-and-app.md) | The render functions and the page, the `pictionagent --config` command, the example configs | Done |
| [202612011125_end-to-end-tier.md](202612011125_end-to-end-tier.md) | Real rounds on the text, computer and Reachy setups with a scripted player | Done |
| [202612011427_the-computer-without-a-voice.md](202612011427_the-computer-without-a-voice.md) | The computer as the body even without `tts`: the text setup and this app's text voice removed, the robot falling back to the computer | Done |
| [202612011440_mute-the-microphone.md](202612011440_mute-the-microphone.md) | A mute button on the page: a `MutableMic` in front of the ASR engine feeding it silence while muted, `set_muted` on the controller | Done |
| [202612011510_a-talkative-host-and-a-slower-round.md](202612011510_a-talkative-host-and-a-slower-round.md) | The host says what it does at each move; a 15-second drawing and an announced 20-second countdown | Done |
| [202612011531_the-robot-celebrates-a-right-guess.md](202612011531_the-robot-celebrates-a-right-guess.md) | The robot always celebrates a right guess with an emotion, in the turn after announcing it | Done |
| [202612011626_continuous-integration.md](202612011626_continuous-integration.md) | The CI workflow: the static gate, the fast tier on three platforms, the end-to-end tier's three setups | In progress |
| [202612021000_game-and-control-tabs.md](202612021000_game-and-control-tabs.md) | A Game tab, open on load, with the drawing as large as the window and the reveal beside it; the page as it was in a Control tab | Done |
| [202612021529_a-faster-image-and-a-whole-outline.md](202612021529_a-faster-image-and-a-whole-outline.md) | The generator on Z-Image-Turbo with a prompt for an isolable subject; the outline traced from the subject's filled silhouette | Done |
| [202612021540_one-move-to-the-drawing.md](202612021540_one-move-to-the-drawing.md) | One `draw_item` Command from the secret to the picture, issued with the category in one response: two reasoning steps fewer before the first line | Done |
| [202612021640_subtitles-on-the-board.md](202612021640_subtitles-on-the-board.md) | Subtitles under the Game tab's board (the host's last line, what the players are saying or last said) and the grace countdown in the canvas's corner | Done |
| [202612021644_the-drawing-after-its-announcement.md](202612021644_the-drawing-after-its-announcement.md) | `draw_item` split into `prepare_drawing` and `start_drawing` so the announcement is heard first; a right guess stopped and reacted to before the words; short answers to wrong guesses | Done |
| [202612021651_a-celebrate-command.md](202612021651_a-celebrate-command.md) | `celebrate`, on a body that plays emotions: a short happy emotion picked among `game.celebration_emotions` for a right guess; `play_emotion` kept for the rest | Done |
| [202612021704_the-players-answered-at-once.md](202612021704_the-players-answered-at-once.md) | The category answered in a response of its own; `prepare_drawing` and `start_drawing` merged into one `draw_item` | Done |
| [202612021716_subtitles-that-fit.md](202612021716_subtitles-that-fit.md) | The subtitles' font shrinks until a long line fits its half, in a row of the same height | Done |
| [202612031547_wica-interactions-mutable-mic.md](202612031547_wica-interactions-mutable-mic.md) | The mute over WICA Interaction's `MutableMic`, this app's copy removed | Done |
| [202612032045_people-not-users.md](202612032045_people-not-users.md) | Follow reachy-mini-bridge's and WICA Interaction's perception rename: users become people (`person_event`, `people_in_view`, "The people around you") | Done |
| [202612130022_on-wica-interaction-session.md](202612130022_on-wica-interaction-session.md) | The game as a WICA Interaction capability on its `Session` ([specs/capability.md](../specs/capability.md) and the specs it updates): `GameCapability`, the config's `game` and `wica_interaction` sections with the family's loaders, the game's prompt section by what the session holds, the text voice, `player_utterance` replaced by `speech_input` and `typed_input` | Done |
| [202612131156_grace-after-the-announcement.md](202612131156_grace-after-the-announcement.md) | The countdown starts once heard ([specs/commands.md](../specs/commands.md)): `start_grace_period` waits for the host's voice to finish the line announcing it, so the players get every second and a countdown never ends unheard while the host speaks | Done |
| [202612151451_game-and-celebrate-as-packages.md](202612151451_game-and-celebrate-as-packages.md) | The game and the celebration as packages of their own ([specs/celebrate.md](../specs/celebrate.md), [specs/project.md](../specs/project.md) "Layout", and the specs updated with them): `capabilities/game/`, body-agnostic; `capabilities/celebrate/`, bound to the robot and playing through its bridge; the app in `app/`, still building both; import rules | Done |
| [202612211409_robot-agnostic-app.md](202612211409_robot-agnostic-app.md) | A robot-agnostic app ([specs/celebrate.md](../specs/celebrate.md), [specs/persona.md](../specs/persona.md) "The body's part", and the specs updated with them): `celebrate` removed, a robot celebrating with its own expressive Command as its part of the persona teaches; the game's `Setup` by `people` and `tracking`, not by body type; WICA Interaction on its `main` | Done |
| [202612211418_the-host-in-a-nao.md](202612211418_the-host-in-a-nao.md) | The host in a Nao ([specs/app.md](../specs/app.md), [specs/persona.md](../specs/persona.md) "The body's part", [specs/e2e.md](../specs/e2e.md), [specs/project.md](../specs/project.md), [specs/ci.md](../specs/ci.md)): `config.nao.example.json` and `prompts/naoqi.md`, no code; the `naoqi` extras; the Nao's live rounds on naoqi-sim and their CI job | Todo |
| _(add plans here — see [_plan-template.md](_plan-template.md))_ | | |

## Status legend

- **Todo** — written, not yet started
- **In progress** — actively being implemented
- **Done** — implemented, verified (lint/type-check/tests pass), and merged
