# Continuous integration

**Status:** In progress

Implements `specs/ci.md`: the static gate and the fast tier on every pull request and push to `main`, and the end-to-end tier's three setups on pushes to `main` and by hand. Adapted from WICA Interaction's workflow. Leaves out a scheduled run with the examples' providers.

## Scope

- `.github/workflows/ci.yml` — the five jobs
- `specs/ci.md`, `specs/_index.md`, `AGENTS.md` — the spec, its row, the project map and the CI note

## Steps

1. The workflow: `check`; `fast-tier` on Linux, macOS and Windows; `e2e-computer-typed`, `e2e-computer-spoken` and `e2e-reachy` on Linux, skipped on pull requests.
2. The spec and its index row; `.github/` in the project map.
3. Open the pull request: its own run is the first check of the static gate and the fast tier on the three platforms.

## Verification

On the pull request: `check` and the three `fast-tier` entries pass. The end-to-end jobs need the two secrets set on the repository, then a manual run from the Actions tab on the branch.
