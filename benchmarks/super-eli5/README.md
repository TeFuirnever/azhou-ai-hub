# super-eli5 benchmark contract

Deterministic script-wiring verification for `super-eli5`.

Run:

```bash
python benchmarks/super-eli5/benchmark.py check
```

Checks performed:
- `audience_compliant`: verifies a minimal valid HTML artifact passes `skills/super-eli5/scripts/check_audience.py` (exit 0).
- `audience_noncompliant`: verifies missing audience metadata and over-budget sentence length fail closed (exit 1).
- `audience_unreadable`: verifies a missing input path fails closed (exit 2).

Fixtures prove verifier wiring only; they never establish explanation quality.
