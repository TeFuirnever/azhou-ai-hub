# Preview Skill setup

Inspect what the CLI would place in a harness skills directory, then confirm that the directory is still empty.

## Sub-features

- Preview linking and copying `super-azhou-info` into a fresh skills directory.
- Read back installation state with `doctor --target`.

## How to get to it (user POV)

- Run `python3 scripts/azhou_hub.py setup --skill super-azhou-info --target "$TARGET" --mode link --json` or use `--mode copy`.
- Run `python3 scripts/azhou_hub.py doctor --skill super-azhou-info --target "$TARGET" --json` to check the target.

## Driving it with the Python CLI runner

Run `.agents/skills/verify-hub-foundation/scripts/run-proof.py setup-preview`. The runner creates an empty target for each mode and records its absolute path in the argv evidence. Each preview must exit 0, identify the requested mode and destination, return a nonempty `planId`, report `applied: false`, and include one `planned` Skill from this checkout. Inspect both directory snapshots for each mode. The second doctor must report `target:super-azhou-info` as `warn` with `not installed at target`, and the final version must match the launch version.

## Gotchas

- An existing install or conflict changes the expected result. Keep the journey's empty target precondition.
- The install path uses reviewed plan arguments and a separate apply action. Use the [setup contract](../../../../docs/foundations.md#setup-inspect-first-apply-explicitly) for an apply journey.
