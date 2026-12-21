---
code:
  - prompts/reachy.md
  - prompts/naoqi.md
tests:
  - tests/app/test_controller.py
  - tests-e2e/scenarios.py
---

# The celebration

**Status:** Implemented

## Purpose

On a right guess, a host with a body celebrates with it before it says a word: the players expect the robot to react, and a right guess without one feels flat. On a body with nothing to celebrate with (the computer), the host just says so and ends the round.

The celebration is **taught, not coded**. The host plays it with the expressive Command its body already has (the Reachy Mini's `play_emotion`, a Nao's `play_reaction`), and the body's part of the persona says how: which Command, which names, and in which order with the host's words. The app adds no Command and no capability for it, and knows no body: a new body celebrates once its persona part says how, without a line of code.

It replaces `celebrate`, a capability bound to the Reachy Mini that played an emotion picked from `game.celebration_emotions` through the robot's bridge. Being bound to one body type, it had to be written again for every robot; the body's persona part does the same job in a few lines of text.

## Decided

### Where it is taught: the body's part of the persona

WICA Interaction composes the persona from a **character**, the top-level `persona_file` every body shares, then the **body's part**, the `persona_file` of the activated body's definition (its `specs/embodiment-switch.md`, "The persona"). Pictionagent's character is `prompts/host.md`; each robot's example config names a body part of its own, `prompts/<body>.md`, and the celebration is in it ([persona.md](persona.md), "The body's part").

A body part says, for the game on that body:

- **What the body is**, and that the host acts only through its Commands and knows only what their results say.
- **Celebrate every right guess** with the body's expressive Command, naming the short, happy names to pick from, a different one from the last time. The list is the body part's: the names of a library the body's own section lists in full ("Your emotions" on the Reachy Mini), kept to the short ones so the players do not wait for the answer.
- **Other moments, sparingly.** The same Command for the round's other real moments (the reveal when time runs out, a very near miss), once or twice a round at most; never on an ordinary wrong guess.
- **One body: never collide, act in order.** Never speak and play an expression in the same turn, never two at once; finishing speaking gives no turn by itself, so what follows goes in a next note.
- **A right guess in two turns.** First: stop what is running and play the celebration, without a word. Next, once it has completed: say the guess is right and call `end_round("guessed")`.

Anything the body needs first is said there too (a body whose motors start off is told to wake them before the round).

| Body part | Its Command | Its names | What it adds |
|---|---|---|---|
| `prompts/reachy.md` | `play_emotion` | `success1`, `success2`, `enthusiastic1`, `enthusiastic2`, `proud3`: the library's happy emotions under 3.5 s | — |
| `prompts/naoqi.md` | `play_reaction` | `Happy`, `Excited`, `Proud`, `Victory`: reaction types, each a random animation of that type the robot has installed | The motors start off: `wake_up` in the response that answers "let's play", and no `rest` during a round; `Surprised` at a near miss, `Disappointed` when time runs out |

### What the game says

Nothing of a body. Its rules say only what the round needs on a right guess (stop, say so, end the round), and on a body with no celebration the host answers a right guess in one go ([game.md](game.md), "The game does not order the host's body").

### What it costs

- **The names are the model's to pick.** `celebrate` picked one for the host, never the same twice in a row. The body part lists a handful of short ones and asks for a different one each time; a name the body refuses comes back as the Command's readable reply, naming the valid ones, and the host plays another.
- **A body part names Commands of its body.** It is written for the body as its example config activates it (`robot_control` on). A config that leaves the body's expressive Command off points at another body part, or at none.
- **Only the live tier checks it.** That the host celebrates first is the model's behaviour: the robot's guessed round checks that the body's expressive Command comes before `end_round` ([e2e.md](e2e.md)). The fast tier checks that the body part is in the prompt, after the character ([session.md](session.md)).

## Testing

- `tests/app/test_controller.py`: a session whose body definition names a persona part has the character, then that part, before the capabilities' sections; no session registers a `celebrate`.
- `tests-e2e/scenarios.py`: on a robot, the guessed round's moves are `draw_item`, the body's expressive Command, then `end_round`: `play_emotion` on the Reachy Mini, `play_reaction` on the Nao ([e2e.md](e2e.md)).

## Open questions

- **A capability again, if the model picks badly.** Should a live run show the host forgetting to celebrate, or reaching for long expressions, a capability per body type, defined by a config and bound to its body, can come back: a shared base with the picking and skipping, a subclass naming each body's Command. Deferred until a run asks for it.
