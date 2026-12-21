---
code:
  - src/pictionagent/capabilities/game/instructions/game_rules.md
tests:
  - tests/capabilities/game/test_instructions.py
---

# Game

**Status:** Implemented

## Purpose

The game itself: what a round is, how it is won or lost, and what the host is taught so it can run one. This spec is the "what". The machinery lives elsewhere and is referenced by name: the World entries and the phase derivation in [world.md](world.md), the Commands in [commands.md](commands.md), the drawing in [drawing.md](drawing.md).

In a WICA app the game engine is the agent plus what its prompt teaches it. So this spec owns the **game-rules fragment** of the persona, `capabilities/game/instructions/game_rules.md`: the text that turns the design below into behaviour. How that fragment is combined with the host's character and the capability fragments is [persona.md](persona.md).

## Decided

### One round

The host drives the whole game. The players never need to know a protocol: the only thing coming in is what they say or type, and the host reads its meaning from where the round is.

1. **Settle the category.** Only when a player says something meaning "let's play" (before that the host chats, "The phases" below), the host offers the categories, or offers to keep the current one. It records the choice with `set_category`. If the players don't care, it picks one.
2. **Pick the item and draw it.** In the step after the category is recorded, the host freely invents a concrete item in the category and passes it to `draw_item`, with a few words. That one Command records it as the host's secret until the round ends, turns it into a list of points, and plays them back segment by segment: the drawing appears progressively on the canvas, with no further move of the host. The picture cannot differ from the secret, since both come from the one argument ("Few moves to the drawing", below).
3. **Judge guesses, at any time.** A guess is just an utterance during the drawing or the grace period. The host judges it itself; there is no mechanical matcher.
   - **Right:** the host stops what is running (`stop_drawing`, `stop_grace_period`), celebrates, and ends the round with `end_round("guessed")`.
   - **Wrong:** the host says so in a few words, now and then with a small hint, and the round goes on. A long answer talks over the drawing, which is the show.
4. **Grace period.** If the drawing finishes unguessed, the host starts a countdown (`start_grace_period`) and tells the players how long is left. If it expires, the host ends the round with `end_round("revealed")`.
5. **Reveal, then the next round.** Ending a round, whatever the outcome, shows the players the picture the drawing was traced from and names the item ([page.md](page.md)). The host then waits for the players; when they want to continue, `start_round` opens a fresh round and keeps the category. If a player asks to stop, the host ends the round with `end_round("cancelled")` and winds down.

### Categories

The category is chosen from a **fixed list** the host validates against: "let's do animals" maps to a real category, and anything off the list is refused. The list is the `categories` field of the `game` config section ([configuration.md](configuration.md)), default:

> Animals, Monuments, Vehicles

The default is short and biased towards concrete items with one clear silhouette, because the generator produces a single closed outline per item ([drawing.md](drawing.md)).

### The phases

A round is a small state machine over `game_phase`:

```
idle ─▶ choosing ─▶ drawing ─▶ grace ─▶ resolved ─▶ choosing …
```

| Phase | Where the round is | What the host drives towards | Left by |
|---|---|---|---|
| `idle` | No round yet | Say hello, mention the game once, chat; start nothing until a player asks | The first category or item being stored |
| `choosing` | A round is opening | The category and a word to the players, then the secret item and its drawing in one move | `draw_item` starting to draw, once its picture is generated |
| `drawing` | The item is being drawn | Narrate, judge guesses | `start_grace_period`, or `end_round` on a correct guess |
| `grace` | Drawing done, clock running | Say how long is left, judge guesses, reveal when time is up | `end_round` |
| `resolved` | Round over | Wrap up, invite the next round, wait for the players | `start_round` |

**A game starts when a player asks.** In `idle` the host greets, says once that it can host a drawing game, and otherwise just talks with the players. It does not list the categories or open a round on seeing someone: on the robot, a face coming into view wakes the host, and going straight into the game left no room to say hello. From the players asking to play until the round is resolved, the host drives.

Two properties keep the host from losing its place:

- **The phase is derived, never set.** There is no `set_phase` Command. `game_phase` is computed from the state the Commands write ([world.md](world.md)), so the host cannot corrupt it by forgetting a bookkeeping call.
- **The World always shows the position.** `game_phase` is in every prompt, stating both the current phase and the move expected next, so the host can push the game forward even when the players go quiet.

### Timing

Round time is the drawing time plus the grace duration; guessing is open during both.

- **Drawing time** is the sum of the per-segment paces ([drawing.md](drawing.md)): about fifteen seconds at the defaults.
- **Grace duration** is the `grace_seconds` field of the `game` section, default 20. The host passes it to `start_grace_period(seconds)` and says it to the players; the game-rules fragment is rendered with the configured value, so the two agree. The seconds count from the end of the line that announces them, so the players get all of them ([commands.md](commands.md), "The countdown starts once heard").
- The two timed moments, the drawing finishing and the grace expiring, are not separate inputs. They reach the host as the **completions** of the long-running `draw_item` and `start_grace_period` Commands.

### Few moves to the drawing

Between the players choosing and the first line on the canvas, the players wait, so that stretch holds as few reasoning steps as it can, and its silence is filled first. Every Command completion wakes a step, and a step costs one to two seconds: measured on a real round, recording the item, generating the drawing and starting it as three Commands, after the category, took 9 to 10 seconds from the players' line to the first line.

A round opens in two steps after the players' choice:

1. **The players are answered at once.** The host records the category and tells the players what comes next, in a response of its own, without choosing its item yet. Issued together with the item, which was tried, the acknowledgement came late: that response is longer to write, was often written without its line and sent back by the guard ([commands.md](commands.md), "The drawing is announced"), and the players heard nothing for about three seconds after choosing. The host is also taught to write its line before its Commands: a model otherwise tends to issue the Command and speak only once it has its result, a step later.
2. **One Command from the secret to the picture.** `draw_item` records the item, generates the drawing and plays it. Nothing wakes the host in between: after the item, the only wait is the generation itself (about two seconds, [drawing.md](drawing.md)), and no wake-up can be lost between the picture and its drawing.

**The words fit in the generation.** Whatever needs saying about the round (watch the board, guess at any time) goes with the category, in step 1. With `draw_item` the host says a few words only ("Got one, here it comes!"), so that it has finished speaking when the first line appears, about two seconds later, with no code waiting on the voice. Starting the drawing in a step of its own, which was tried for the same purpose, cost a model call more and could leave a prepared drawing never started, when its wake-up reached the host in the middle of another step (WICA then dropped those; it now keeps them for one follow-up step).

### The game does not order the host's body

How a body reacts to a right guess, and whether that comes before or after the host's words, is said by the body's part of the persona ([celebrate.md](celebrate.md)): on a robot, it celebrates first, in silence, with its own expressive Command, and speaks in the turn that Command's completion gives. The game's rules and Commands say only what the round needs (stop, say so, end) and nothing about that order, so on a body with no reaction the host answers a right guess in one go.

### Resolution

Ending a round is always an explicit act of the host, `end_round(outcome)`, because judging a guess is its own reasoning. The outcome is `guessed`, `revealed` or `cancelled`.

Resolution is safe by construction, not by perfect sequencing ([commands.md](commands.md), "Round safety"): `end_round` is first-writer-wins, it stops a running drawing and grace clock itself, and `start_round` is refused while a round is live. The host is still taught to stop explicitly before ending, so the picture freezes and the clock halts when the guess lands.

The reveal rides `end_round`, so the host cannot narrate after it and then reveal. It is taught to do its "here is what I drew" build-up just before the call.

### The host talks the players through it

The players see the canvas and hear (or read) the host; they never see its Commands. So **every move comes with a short line, in the same response**, saying what the host is doing or what happens next: the category settled, an item chosen (never named) and its drawing on the way, a guess judged, the drawing finished and the countdown started with how many seconds are left, time up, the reveal. A move made silently leaves the players wondering what is happening. The lines stay short, one sentence each, and never name the item before the round is over.

Two moments are announced without fail: **that the drawing is coming**, before it starts (with the category, and in the few words that go with `draw_item`), and **the start of the countdown**, with its length in seconds.

### The secret

The item is secret until the round is resolved. The host never says or spells it, whatever the players ask; hints about the drawing are fine. It never writes it anywhere in its response either, private text included, since the conversation shows that text: the item goes into `draw_item` and nowhere else. The picture the drawing was traced from is part of the secret. Redacting both on the players' screen is the page's job ([page.md](page.md), "The secret").

### What the game-rules fragment says

`persona/game_rules.md` teaches, in this order:

1. that the host drives the game and reads every utterance in the light of the current phase;
2. that every move comes with a short line saying what it is doing;
3. each phase and the Commands to reach for in it, in the order above, with what to say at each step;
4. how to judge a guess, and the stop-then-end habit on a correct one;
5. that `end_round` reveals the picture, so the build-up comes before it;
6. the secret rule;
7. how to stop when the players ask.

It names Commands and World entries exactly as [commands.md](commands.md) and [world.md](world.md) do. It says nothing about how the host speaks, hears or moves: that is the other fragments' of the game's section, and the other capabilities' sections ([persona.md](persona.md)). It contains one placeholder, `{grace_seconds}`.

## Open questions

- **Scoring and player identities.** `end_round`'s outcome is the hook a score would build on; with a robot that sees the players, who guessed could be tracked. Deferred.
- ~~**Guesses lost mid-step.**~~ Settled upstream: WICA keeps an utterance that arrives while the host is reasoning, and answers it in one follow-up step once the step in flight ends, unless it has lapsed meanwhile (its time-to-live, or a newer write).
- **Tunable defaults.** The category list, the 15-second drawing and the 20-second grace are starting points to adjust as rounds are played.
