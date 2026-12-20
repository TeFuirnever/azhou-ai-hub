---
name: azhou-workbench
description: Inspect Super Workbench metrics for the current ZCode conversation or guide opening the ZCode Workbench panel.
---

# Super Workbench

1. Run `node <plugin-dir>/scripts/token-rate.mjs --turn --current` (or `node <plugin-dir>/scripts/token-rate.mjs` for the latest request and session totals) to read real timing, TTFT, and output token rate from the local ZCode usage database.
2. Report the measured metrics concisely, or honestly state when no completed turn data is available yet without inventing values.
3. Remind the user that in ZCode Desktop they can also click the generation rate item in the composer footer to open the live Workbench panel. Session history and local resources are available on the same panel.
