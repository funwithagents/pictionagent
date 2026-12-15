---
code:
  - src/pictionagent/capabilities/game/world.py
tests:
  - tests/capabilities/game/test_world.py
---

# World

**Status:** Implemented

## Purpose

The state the host reasons over: the game's World entries and which of them the model sees, how what the players say reaches the host, and how `game_phase` is derived and kept current. Implemented in `world.py`, which touches only WICA's `World` and declares the entries as WICA Interaction's `InputEntry` records.

Out of scope: the Commands that write these entries ([commands.md](commands.md)), the engine that produces the drawing payloads ([drawing.md](drawing.md)), and the capability that carries these entries onto a running agent ([capability.md](capability.md)). Other capabilities' entries are theirs: what the players say (`hearing`'s `speech_input`, the page's `typed_input`), the players a robot sees (its `people`).

## Decided

### Two kinds of entry

- **Shown to the model:** a small curated set — the categories, the chosen category, the secret item, and `game_phase`, which summarises where the round is.
- **Internal** (`include_in_prompt=False`): the mechanical signals and the drawing payloads. They exist to derive `game_phase`, drive playback and feed the reveal, never to clutter the prompt. `drawing_image` in particular depicts the secret and is of no use to the model.

### The entries

| Key | Type | In prompt | Triggers | Written by |
|---|---|---|---|---|
| `categories` | `list` | yes | no | The game's producer, once, from the config |
| `selected_category` | `str` | yes | no | `set_category` |
| `secret_item` | `str` | yes | no | `draw_item`; reset by `start_round` |
| `game_phase` | `GamePhase` | yes | no | The game's producer: seeded, then its derivation listener |
| `drawing_points` | `list` | no | no | `draw_item`; reset by `start_round`, `clear_drawing` |
| `drawing_image` | PIL `Image` | no | no | `draw_item`; reset with `drawing_points` |
| `drawing_status` | `DrawingStatus` | no | no | `draw_item`; reset with `drawing_points` |
| `grace_status` | `GraceStatus` | no | no | `start_grace_period`; reset by `start_round` |
| `grace_ends_at` | `datetime` (UTC) | no | no | `start_grace_period`, just before `running`; reset by `start_round`. Only the page reads it, to count down |
| `round_outcome` | `RoundOutcome` | no | no | `end_round`; reset by `start_round` |

None of the game's entries triggers the agent: each is written by the agent's own Commands, or derived from them, and must not wake it again. What wakes it is what the players say (below) and WICA's own wake, the completion of a Command.

**Types.** The four state-machine entries are `enum.StrEnum`s registered with their class as the entry type, so WICA rejects any value that is not a member:

- `GamePhase`: `idle`, `choosing`, `drawing`, `grace`, `resolved`
- `DrawingStatus`: `generating`, `running`, `done`, `stopped`
- `GraceStatus`: `running`, `expired`, `cancelled`
- `RoundOutcome`: `guessed`, `revealed`, `cancelled`

"Not started" is `None` for all of them, except `game_phase`, which is never `None` once seeded.

### How the shown entries read in the prompt

| Entry | Unset | Set |
|---|---|---|
| `categories` | "No categories are available." | "The categories to choose from are: A, B, C." |
| `selected_category` | "No category has been chosen for this round yet." | "The chosen category for this round is A." |
| `secret_item` | "You haven't chosen a secret item to draw yet." | "Your secret item to draw is "X". Keep it secret — never reveal it until the round is over." |
| `game_phase` | — | The phase and the expected next move (below) |

### What the players say

The players reach the host through two inputs of other capabilities, the same for every game built on WICA Interaction:

| Entry | Capability | Written when | Reads in the prompt |
|---|---|---|---|
| `speech_input` | `hearing` | A closed speech segment, an empty one included | "You hear someone say: "…"" |
| `typed_input` | the page | A line typed in the text box, stripped, an empty one ignored | "Someone typed: "…"" |

Nothing is pre-classified: a guess is a line the host judges during `drawing` or `grace`. Both **trigger** the agent and are **transient**, with a TTL of 2 seconds: the step they trigger observes them, then the World clears them and they are omitted from every later prompt. This matters here more than in a plain conversation: the host is also woken by its own Commands completing (the drawing finishing, the clock expiring), and on those steps a lingering line would be judged again as if it had just been said. They say what was heard or typed, not who said it: neither can tell the players apart.

The game has no input of its own for them: it reads its players' lines as the prompt shows them, and its rules teach how to judge each ([persona.md](persona.md)).

### Deriving `game_phase`

`derive_phase(selected_category, secret_item, drawing_status, grace_status, round_outcome)` is a pure function; the first matching row wins:

| Condition | Phase |
|---|---|
| `round_outcome` is set | `resolved` |
| `grace_status` is set (any value) | `grace` |
| `drawing_status` is `running`, `done` or `stopped` | `drawing` |
| a category or an item is set | `choosing` |
| otherwise | `idle` |

- **`done` and `stopped` stay in `drawing`.** `done` is the beat where the drawing has finished and the host must start the grace clock; `stopped` is the beat where a guess landed and the host is about to end the round. Both are moves of the drawing phase. Only `generating` (the item chosen, its picture not drawn yet) belongs to `choosing`: nothing is on the canvas, and a failed generation leaves the host choosing another item.
- **Any grace status stays in `grace`**, `cancelled` included, until the outcome is committed.
- **The reset reopens the loop.** `round_outcome` and `grace_status` are checked first, so a finished round would derive `resolved` for ever unless they are cleared. `start_round` clears them, along with the secret and the drawing payload, and keeps the category; the kept category derives `choosing`.

`current_phase(world)` derives it on the spot from the committed entries; the Commands' guards use it rather than the `game_phase` entry, whose listener runs asynchronously and may lag a write just made.

A listener on each of the five inputs recomputes the phase and writes `game_phase`. The entry does not trigger the agent and is not one of its own inputs, so this neither wakes the agent nor loops.

`game_phase` renders as a fixed line per phase, stating the phase and the next move, for example: "Phase: grace — the drawing is done and the clock is running; keep judging guesses, and end_round when it expires (ending the round reveals the picture automatically)." The line depends on the phase alone. There is no live second count in the prompt.

### Declared here, carried by the game's capability

`game_entries()` returns every entry above as WICA Interaction's `InputEntry` records, with their types, their serializers and `include_in_prompt=False` on the internal ones; the game's capability registers them when the session adds it ([capability.md](capability.md)). WICA allows `update()` only on a running World and `add_listener` only on a registered key, so writing the first values and installing the derivation listener wait for the capability's producer to start: `categories` from the config and the initial `game_phase` (`idle`), written through the `deliver` the session gives it.

`world.py` exposes the entry keys as constants, so the Commands, the board and the tests never spell a key as a bare string.

## Open questions

- **A line's lifetime.** 2 seconds is WICA Interaction's, taken from a plain spoken conversation. A guess that arrives just before a Command completes is observed by whichever step runs first; whether a longer TTL helps or hurts the game is to be tried, in WICA Interaction.
- **A guess history or score entry.** Not needed while nothing is scored; see [game.md](game.md).
