# super-ask-azhou benchmark contract

Deterministic script-wiring verification for `super-ask-azhou`.

Run:

```bash
python benchmarks/super-ask-azhou/benchmark.py check
```

Checks performed:
- `routing_index_check`: verifies `skills/super-ask-azhou/scripts/generate_routing_index.py --check` passes against the repository manifest.

Fixtures prove verifier wiring only; they never measure routing recall or model behavior.
