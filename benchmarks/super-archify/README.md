# super-archify benchmark contract

Deterministic script-wiring verification for `super-archify`.

Run:

```bash
python benchmarks/super-archify/benchmark.py check
```

Checks performed:
- `package_surfaces`: verifies required skill entrypoints, renderer, sample IR, and validator scripts exist.
- `check_render_output_wiring`: renders the bundled workflow example into a temporary directory and checks `scripts/check-render-output.mjs` passes the rendered output and rejects a broken HTML fixture (explicitly skipped when `node` is unavailable).

Fixtures prove verifier wiring only; they never establish real-task diagram quality.
