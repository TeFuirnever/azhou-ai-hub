# super-diagram-design benchmark contract

Deterministic script-wiring verification for `super-diagram-design`.

Run:

```bash
python benchmarks/super-diagram-design/benchmark.py check
```

Checks performed:
- `self_check_wiring`: runs `self_check.py` against `assets/example-flowchart.html` and verifies a remote-image HTML fixture fails `--offline`.
- `verify_geometry_wiring`: runs `verify_geometry.py` against `assets/example-flowchart.html`.
- `mermaid_extract_wiring`: runs `mermaid_extract.py --json` on a synthetic Mermaid flowchart fixture.
- `export_svg_wiring`: runs `export_svg.py` to export `assets/example-flowchart.html` into a temporary `.svg`.

Fixtures prove verifier wiring only; they never establish visual layout quality or model performance.
