# People, not users

**Status:** Done

Follows reachy-mini-bridge 55c9373 and WICA Interaction 5c38297, which renamed the confirmed tracks in front of the robot from users to people. Moves the lock to both, and updates every place this app names the robot's perception: the World entries `user_event`/`users_in_view` become `person_event`/`people_in_view`, and the robot's persona section is now "The people around you". No behaviour changes.

## Scope

- `uv.lock` — reachy-mini-bridge f0310f8 → 55c9373, wica-interaction 26f2607 → 5c38297
- `src/pictionagent/persona/reachy.md` — points at "The people around you"
- `tests-e2e/conftest.py` — the player's arrival is awaited on `person_event`
- `specs/e2e.md`, `specs/_overview.md` — the new words (editorial: the specs describe the same behaviour)
- `tests/test_persona.py`, `tests/test_capabilities.py`, `tests/test_controller.py`, `tests/test_conversation.py`, `tests/test_page.py` — fixtures in the new names

## Steps

1. `uv lock --upgrade-package wica-interaction --upgrade-package reachy-mini-bridge`, then `uv sync --dev`.
2. Rename the references above.

## Verification

Lint, type check and the fast tier pass. The robot's end-to-end round (`tests-e2e/test_reachy.py`) exercises the arrival on `person_event` in the simulator.
