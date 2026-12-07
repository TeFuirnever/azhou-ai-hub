# super-rederive benchmark contract

Deterministic script-wiring verification for `super-rederive`.

Run:

```bash
python benchmarks/super-rederive/benchmark.py check
```

Checks performed:
- `structure_analysis_wiring`: runs `skills/super-rederive/scripts/structure.py` on a synthetic 2-file Python project.
- `runtime_state_parity`: verifies `skills/super-rederive/scripts/azhou_runtime_state.py` matches `scripts/azhou_runtime_state.py` byte-for-byte.
- `history_reference_script`: verifies `skills/super-rederive/scripts/history.sh` SHA-256 and runs `sh -n` on POSIX (explicitly skipped on Windows).

Fixtures prove verifier wiring only; they never evaluate real-session teaching quality.
