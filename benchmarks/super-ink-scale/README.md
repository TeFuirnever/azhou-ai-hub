# Super Ink Scale wiring

Run `python3 benchmarks/super-ink-scale/benchmark.py check` from the checkout.
Synthetic fixtures verify path and byte inventory, and the default three-arm selection rule. Wayfinding tests drive the JSONL CLI against an independent Git checkout, including lost path prefixes and rejected handoffs after missing, unapproved, or unreported reads. They do not measure agent performance or prove that any text can be deleted.

After independent judging and unblinding, `benchmark.py score <ledger.json>` accepts a local JSON ledger with `tasks` (one or two task IDs) and `runs`. Each run supplies `task`, `arm` (A/B/C), `replicate` (1–3), `score` (0–10), `hard_pass` (boolean) and `audit` (clean/contaminated/unknown). The scorer does not verify model identity or trace integrity and must not substitute for preregistration or auditor review. Keep raw ledgers and transcripts out of Git.
