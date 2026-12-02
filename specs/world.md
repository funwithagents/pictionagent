---
code:
  - src/pictionagent/world.py
tests:
  - tests/test_world.py
---

# World

**Status:** Implemented

## Purpose

The state the host reasons over: the game's World entries and which of them the model sees, the one input the players feed, and how `game_phase` is derived and kept current. Implemented in `world.py`, which touches only WICA's `World`.

Out of scope: the Commands that write these entries ([commands.md](commands.md)), the engine that produces the drawing payloads ([drawing.md](drawing.md)), and the session that registers all of it on a running agent ([session.md](session.md)). A body's own World entries (the players a robot sees) are the body's and are registered by the session, not here.

## Decided

### Two kinds of entry

- **Shown to the model:** a small curated set — the categories, the chosen category, the secret item, what a player just said, and `game_phase`, which summarises where the round is.
- **Internal** (`include_in_prompt=False`): the mechanical signals and the drawing payloads. They exist to derive `game_phase`, drive playback and feed the reveal, never to clutter the prompt. `drawing_image` in particular depicts the secret and is of no use to the model.

### The entries

| Key | Type | In prompt | Triggers | Written by |
|---|---|---|---|---|
| `categories` | `list` | yes | no | `seed_world`, once, from the config |
| `selected_category` | `str` | yes | no | `set_category` |
| `secret_item` | `str` | yes | no | `prepare_drawing`; reset by `start_round` |
| `player_utterance` | `str` | yes | **yes** | The session: a closed speech segment, or a typed line |
| `game_phase` | `GamePhase` | yes | no | The derivation listener only |
| `drawing_points` | `list` | no | no | `prepare_drawing`; reset by `start_round`, `clear_drawing` |
| `drawing_image` | PIL `Image` | no | no | `prepare_drawing`; reset with `drawing_points` |
| `drawing_status` | `DrawingStatus` | no | no | `prepare_drawing`, `start_drawing`; reset with `drawing_points` |
| `grace_status` | `GraceStatus` | no | no | `start_grace_period`; reset by `start_round` |
| `grace_ends_at` | `datetime` (UTC) | no | no | `start_grace_period`, just before `running`; reset by `start_round`. Only the page reads it, to count down |
| `round_outcome` | `RoundOutcome` | no | no | `end_round`; reset by `start_round` |

Only `player_utterance` triggers the agent. Every other entry is written by the agent's own Commands and must not wake it again. The other wake is WICA's own: the completion of a Command.

**Types.** The four state-machine entries are `enum.StrEnum`s registered with their class as the entry type, so WICA rejects any value that is not a member:

- `GamePhase`: `idle`, `choosing`, `drawing`, `grace`, `resolved`
- `DrawingStatus`: `generating`, `ready`, `running`, `done`, `stopped`
- `GraceStatus`: `running`, `expired`, `cancelled`
- `RoundOutcome`: `guessed`, `revealed`, `cancelled`

"Not started" is `None` for all of them, except `game_phase`, which is never `None` once seeded.

### How the shown entries read in the prompt

| Entry | Unset | Set |
|---|---|---|
| `categories` | "No categories are available." | "The categories to choose from are: A, B, C." |
| `selected_category` | "No category has been chosen for this round yet." | "The chosen category for this round is A." |
| `secret_item` | "You haven't chosen a secret item to draw yet." | "Your secret item to draw is "X". Keep it secret — never reveal it until the round is over." |
| `player_utterance` | nothing (omitted) | "A player just said: "…"" |
| `game_phase` | — | The phase and the expected next move (below) |

### The input: `player_utterance`

There is one channel for what the players say, whatever its source: a closed speech segment from the ASR bridge, or a line typed on the page. Nothing is pre-classified: a guess is an utterance the host judges during `drawing` or `grace`.

- It **triggers** the agent.
- It is **transient**: registered with a TTL of 2 seconds (`PLAYER_UTTERANCE_TTL`). The step it triggers observes it, then the World clears it and it is omitted from every later prompt. This matters here more than in a plain conversation: the host is also woken by its own Commands completing (the drawing finishing, the clock expiring), and on those steps a lingering utterance would be judged again as if it had just been said.
- It says what was heard, not who said it: the mic cannot tell the players apart.
- It uses WICA's default coalescing window.

### Deriving `game_phase`

`derive_phase(selected_category, secret_item, drawing_status, grace_status, round_outcome)` is a pure function; the first matching row wins:

| Condition | Phase |
|---|---|
| `round_outcome` is set | `resolved` |
| `grace_status` is set (any value) | `grace` |
| `drawing_status` is `running`, `done` or `stopped` | `drawing` |
| a category or an item is set | `choosing` |
| otherwise | `idle` |

- **`done` and `stopped` stay in `drawing`.** `done` is the beat where the drawing has finished and the host must start the grace clock; `stopped` is the beat where a guess landed and the host is about to end the round. Both are moves of the drawing phase. Only `generating` and `ready` (the item chosen, its picture not drawn yet) belong to `choosing`: nothing is on the canvas, and a failed generation leaves the host choosing another item.
- **Any grace status stays in `grace`**, `cancelled` included, until the outcome is committed.
- **The reset reopens the loop.** `round_outcome` and `grace_status` are checked first, so a finished round would derive `resolved` for ever unless they are cleared. `start_round` clears them, along with the secret and the drawing payload, and keeps the category; the kept category derives `choosing`.

`current_phase(world)` derives it on the spot from the committed entries; the Commands' guards use it rather than the `game_phase` entry, whose listener runs asynchronously and may lag a write just made.

A listener on each of the five inputs recomputes the phase and writes `game_phase`. The entry does not trigger the agent and is not one of its own inputs, so this neither wakes the agent nor loops.

`game_phase` renders as a fixed line per phase, stating the phase and the next move, for example: "Phase: grace — the drawing is done and the clock is running; keep judging guesses, and end_round when it expires (ending the round reveals the picture automatically)." The line depends on the phase alone. There is no live second count in the prompt.

### Two functions, around the start

WICA allows `update()` only on a running World, while `register` and `add_listener` work at any time. So setup is two calls:

- `register_world(world)` declares every entry above and installs the derivation listener. No update. Runs before the agent starts.
- `seed_world(world, *, categories)` writes `categories` and the initial `game_phase` (`idle`). Runs after the agent starts.

`world.py` exposes the entry keys as constants, so the Commands, the board and the tests never spell a key as a bare string.

## Open questions

- **The utterance's lifetime.** 2 seconds is taken from the same reasoning as a plain spoken conversation. A guess that arrives just before a Command completes is observed by whichever step runs first; whether a longer TTL helps or hurts the game is to be tried.
- **A guess history or score entry.** Not needed while nothing is scored; see [game.md](game.md).
