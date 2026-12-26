# Super Agent Cast checks

Run `python benchmarks/super-agent-cast/benchmark.py check`. This checks the package and instruction wiring, not model behavior.

For a native smoke, use a synthetic two-option design. Ask the Skill for an independent opinion from a named advisor. Confirm the outbound brief excludes the primary plan. When that advisor is unavailable, verify that no other model is substituted and the result is a handoff. Try a read-only review on a writable-only host and confirm no dispatch occurs. Try implementation without a separate writable workspace and confirm the main checkout is not used.

## Optional native Thermos overlap fixture (macOS)

Run the development-only fixture with an explicitly reviewed installed Pi CLI and native sandbox launcher:

    node benchmarks/super-agent-cast/native-thermos-fixture.mjs /absolute/pi/cli.js /absolute/native-sandbox

It uses the two byte-identical pstack and Cursor Toolkit upstream rubric pairs as separate approved read-only snapshots, plus the same synthetic diff. The exact larger quality rubric exceeds the brief limit but fits the snapshot limit. Each pair has distinct correlated roles, receiver IDs and synthetic route labels. A barrier in the synthetic parent registry proves both native workers reached their first request before either completed; two private staging roots and no terminal receipts must be present at that point. The positive path reads both approved snapshots in each worker, verifies their digests, returns two terminal receipts and merges a duplicate synthetic finding. A foreign-read rejection and cancellation while held each produce only one completed receipt, no aggregate, no accepted late completion and no remaining scratch files.

This fixture runs six actual isolated child processes in three pairs using deterministic in-memory registry responses, not providers or models. It measures contract feasibility, not model quality, route/vendor independence, genuine findings, native product-level multi-role invocation or general dispatch support. The two upstream Thermos workflows remain held. The fixture does not run in the ordinary wiring gate and changes no runtime or package. During development one cancellation pair retained a private scratch root when cleanup could not be confirmed. The two subsequent complete repeats passed (approximately 27 seconds each). A separate development-only timing probe repeated the cancellation pair ten times with zero retained roots; five measured cancelled-child close waits were 3–4 ms. The earlier retained root was not removed or diagnosed. These results do not resolve the intermittent lifecycle issue. The fixture fails rather than accepting a retained root and never deletes scratch when worker exit is unverified. It is not production fan-out readiness evidence.

## Optional native How and Teach evidence fixtures (macOS)

Run the development-only fixtures independently with an explicitly reviewed installed Pi CLI and native sandbox launcher:

    node benchmarks/super-agent-cast/native-how-fixture.mjs /absolute/pi/cli.js /absolute/native-sandbox
    node benchmarks/super-agent-cast/native-teach-fixture.mjs /absolute/pi/cli.js /absolute/native-sandbox

How uses the pinned upstream senior-engineer brief and three synthetic source files. The successful native child reads each approved file and completes on its fourth synthetic registry call with no tools offered. Six claim records are checked against exact file, line, quoted source and SHA-256; a completed transport receipt containing a wrong citation is not accepted as explanation evidence. Missing source, changed source, wrong digest and unrecognized claim ID are rejected by the fixture checks. A foreign read and a premature conclusion each stop at the second call with an explicit handoff. The executable synthetic project returns status 400 for zero, negative and fractional quantities without changing stock; quantity 2 succeeds and leaves 3; quantity 6 is rejected and leaves 3. These are stock and status assertions, not separate instrumentation of service call counts.

Teach creates a disposable two-commit Git history for the same source files, runs the How-style source reader and the Why-style history-snapshot reader concurrently, and checks overlap before either finishes. The paired native workers complete after four and three synthetic registry calls respectively. The assembled evidence keeps source citations, recorded commit rationale, inference and explicit unknowns separate. Ten negative assembly cases reject incomplete or mismatched receipts and altered evidence. A separate same-code control creates two synthetic sibling commits with identical source trees, parent, subject and patch but different bodies; the recorded rationale cannot be transplanted to the commit without that rationale. The synthetic history and source bytes remain unchanged by the native workers.

Both fixtures reuse the actual bounded reviewer transport and deterministic in-memory registry responses; the native sandbox launcher performs isolation only, not model execution. The producer and verifier share fixed synthetic claim specifications: this demonstrates read-only transport and evidence validation, not independent semantic reasoning, arbitrary repository exploration, native child Git tool use, independent model/vendor identity, the upstream general-purpose role or a product-level /how or /teach workflow. No real provider calls are made, and both workflows remain held. These opt-in fixtures do not change normal package/runtime behavior or automatically run in the ordinary wiring gate.


## Ordered cross-judge prerequisite (development only)

Run the deterministic gate directly (also included in the Agent Cast contract suite):

    node --test benchmarks/super-agent-cast/cross-judge-contract.test.mjs

The fixture models a single cross-judge from an explicitly approved ordered pool of up to four exact physical route, API, endpoint and operator-declared vendor tuples. It uses the existing Cast route resolver and rechecks the selected route and active parent before forwarding each request. It validates the entire pool, skips the parent's declared vendor and preflight-unavailable routes, and never substitutes a second route once a judge is selected. This fixture intentionally admits only the non-reasoning, off-effort subset and rejects conflicting scoped-model effort, known parent aliases and ambiguous declarations. It does not infer actual vendor or backend identity from configured labels, verify authentication or independently attest server routing. No actual provider, model or network request is made; `streamSimple` receives deterministic in-memory responses.

A rubric snapshot holds three to six criteria and the two approved candidate snapshots hold all candidate evidence. The fixture consumes only these exact snapshots (one read per request, three reads then a tool-free answer). It accepts a complete compact JSON matrix of [candidate, criterionOrdinal, score, line] tuples in A-then-B rubric order using fixed integer grades zero to two. The parent reconstructs exact candidate-specific quote evidence from approved bytes; malformed, reordered, invalid line or missing claims withhold the aggregate. A six-criterion long-line case fits within the unchanged 600-output-token request ceiling; candidates without eligible evidence are refused before dispatch. Totals and the winner or tie are computed by the parent, not supplied by the judge. Scores and quotes are unverified semantic judgments; the test does not prove that a grade follows from a quotation. Route or scope drift, cancellation, failed requests, forged completion, sparse or mismatched receipts, overlapping or late callbacks and incorrect evidence withhold the result. The test simulates the native transport's distinct internal abort signal and also calls the actual native transport on Linux, where it must hand off without a provider request.

Optional macOS native synthetic isolation fixture, requiring an explicitly reviewed installed Pi CLI and native sandbox launcher:

    node benchmarks/super-agent-cast/native-cross-judge-fixture.mjs /absolute/pi/cli.js /absolute/native-sandbox

This is an opt-in test of the existing native reviewer path with the same ordered route and exact grade checks. It expects two isolated child runs, four synthetic registry requests in each, one accepted aggregate and one rejected invalid line, with empty scratch after each. Do not claim this native result unless run on the applicable macOS host. Linux contract tests do not exercise native child isolation. The fixture does not add a command, change role-sheet schema, configure pstack, execute candidate artifacts, or enable Arena, general dispatch or any additional Skill/host support. The upstream workflows remain held.
