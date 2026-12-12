# Super Agent Cast checks

Run `python benchmarks/super-agent-cast/benchmark.py check`. This checks the package and instruction wiring, not model behavior.

For a native smoke, use a synthetic two-option design. Ask the Skill for an independent opinion from a named advisor. Confirm the outbound brief excludes the primary plan. When that advisor is unavailable, verify that no other model is substituted and the result is a handoff. Try a read-only review on a writable-only host and confirm no dispatch occurs. Try implementation without a separate writable workspace and confirm the main checkout is not used.
