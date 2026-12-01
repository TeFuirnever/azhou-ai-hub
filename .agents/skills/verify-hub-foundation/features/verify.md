# Run repository verification

Run the standard checkout gate through the Foundation CLI and capture the result for the checked-out revision.

## Sub-features

- The `verify` command runs the repository gate and returns its aggregate exit code.

## How to get to it (user POV)

- Run `python scripts/azhou_hub.py verify` from the checkout root in the configured contributor environment.

## Driving it with the Python CLI runner

Complete the [contributor verification setup](../../../../CONTRIBUTING.md#start) and freeze writes to the candidate. Run `.venv/bin/python .agents/skills/verify-hub-foundation/scripts/run-proof.py verify` from the checkout root. Read the command transcript through its final summary. A passing run exits 0 and ends with `verification passed`.

## Gotchas

- If the pinned comment lexer is missing, install it using the documented contributor setup and repeat in a new evidence directory.
- Preserve any gate failures with the full output and original exit code. A text search for a passing substep cannot establish the aggregate result.
