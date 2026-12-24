# Super Agent Cast checks

Run `python benchmarks/super-agent-cast/benchmark.py check`. This checks the package and instruction wiring, not model behavior.

For a native smoke, use a synthetic two-option design. Ask the Skill for an independent opinion from a named advisor. Confirm the outbound brief excludes the primary plan. When that advisor is unavailable, verify that no other model is substituted and the result is a handoff. Try a read-only review on a writable-only host and confirm no dispatch occurs. Try implementation without a separate writable workspace and confirm the main checkout is not used.

## Optional native Thermos overlap fixture (macOS)

Run the development-only fixture with an explicitly reviewed installed Pi CLI and native sandbox launcher:

    node benchmarks/super-agent-cast/native-thermos-fixture.mjs /absolute/pi/cli.js /absolute/native-sandbox

It uses the two byte-identical pstack and Cursor Toolkit upstream rubric pairs as separate approved read-only snapshots, plus the same synthetic diff. The exact larger quality rubric exceeds the brief limit but fits the snapshot limit. Each pair has distinct correlated roles, receiver IDs and synthetic route labels. A barrier in the synthetic parent registry proves both native workers reached their first request before either completed; two private staging roots and no terminal receipts must be present at that point. The positive path reads both approved snapshots in each worker, verifies their digests, returns two terminal receipts and merges a duplicate synthetic finding. A foreign-read rejection and cancellation while held each produce only one completed receipt, no aggregate, no accepted late completion and no remaining scratch files.

This fixture runs six actual isolated child processes in three pairs using deterministic in-memory registry responses, not providers or models. It measures contract feasibility, not model quality, route/vendor independence, genuine findings, native product-level multi-role invocation or general dispatch support. The two upstream Thermos workflows remain held. The fixture does not run in the ordinary wiring gate and changes no runtime or package. During development one cancellation pair retained a private scratch root when cleanup could not be confirmed. The two subsequent complete repeats passed (approximately 27 seconds each). A separate development-only timing probe repeated the cancellation pair ten times with zero retained roots; five measured cancelled-child close waits were 3–4 ms. The earlier retained root was not removed or diagnosed. These results do not resolve the intermittent lifecycle issue. The fixture fails rather than accepting a retained root and never deletes scratch when worker exit is unverified. It is not production fan-out readiness evidence.
