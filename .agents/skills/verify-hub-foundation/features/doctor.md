# Diagnose a checkout

Check repository shape, Python, Git and canonical package presence before using the CLI.

## Sub-features

- Basic doctor returns a structured summary and named checks for the checkout.

## How to get to it (user POV)

- Run `python3 scripts/azhou_hub.py doctor --json` from the checkout root.

## Driving it with the Python CLI runner

Use a Git checkout with Python 3.11+ and the canonical packages present. Run `.agents/skills/verify-hub-foundation/scripts/run-proof.py doctor`. Expect `valid: true`, `status: healthy`, passing `repository_shape`, `python`, `git_metadata` and `package:super-azhou-info` checks. The Git check's details show the revision.

## Gotchas

- Doctor can return exit 0 with `status: degraded` and warning rows. Check the status and each relevant row.
- Basic doctor leaves target and full verification checks skipped. Use [Preview Skill setup](setup-preview.md) for a target observation and [Run repository verification](verify.md) for the full gate.
