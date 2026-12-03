---
name: azhou-workbench
description: Inspect Azhou Agent Workbench metrics for the current ZCode conversation or guide opening the ZCode Workbench panel and history dashboard.
---

# Azhou Agent Workbench

1. Run `node <plugin-dir>/scripts/token-rate.mjs --turn --current` (or `node <plugin-dir>/scripts/token-rate.mjs` for the latest request and session totals) to read real timing, TTFT, and output token rate from the local ZCode usage database.
2. Report the measured metrics concisely, or honestly state when no completed turn data is available yet without inventing values.
3. Remind the user that in ZCode Desktop they can also click the generation rate item in the composer footer to open the live Workbench side panel, or run `/dashboard` for the browser history dashboard.
