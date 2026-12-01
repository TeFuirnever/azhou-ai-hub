# Identify a checkout

See which revision is running and what the checkout exposes.

## Sub-features

- `version` reports the checked-out commit, branch and dirty state.
- `info` identifies the checkout and lists the Foundation commands and canonical Skills.

## How to get to it (user POV)

- Run `python3 scripts/azhou_hub.py version --json` from the checkout root.
- Run `python3 scripts/azhou_hub.py info --json` from the same directory.

## Driving it with the Python CLI runner

Use a Git checkout with a resolvable HEAD. Run `.agents/skills/verify-hub-foundation/scripts/run-proof.py identity`. The version commit must match `git rev-parse HEAD`. Info must identify this checkout, repeat the commit, branch and dirty state, list the five Foundation commands and include `super-azhou-info` among the installable Skills.

## Gotchas

- A dirty checkout can still return valid JSON. Freeze source changes before making a claim tied to a particular revision.
- The Git commit identifies checkout code. For release and installation evidence, use the relevant release or host entry point.
