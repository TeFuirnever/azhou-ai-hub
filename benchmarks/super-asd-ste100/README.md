# super-asd-ste100 benchmark contract

Deterministic script-wiring verification for `super-asd-ste100`.

Run:

```bash
python benchmarks/super-asd-ste100/benchmark.py check
```

Checks performed:
- `ste_lint_selftest`: runs `skills/super-asd-ste100/scripts/ste-lint.py --selftest`.
- `ste_lint_wiring`: verifies a clean controlled-English fixture passes and a fixture with a semicolon and marketing adjective fails with exit 1 and expected rule IDs.

Fixtures prove verifier wiring only; they never measure rewrite quality.
