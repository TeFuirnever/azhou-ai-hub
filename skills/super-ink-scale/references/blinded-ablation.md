# Blinded instruction ablation

## Pre-register before candidate work

Freeze base revision and the exact text path allowlist; store Git tree/diff identities, task prompts, independent probe and rubric digests, intended text exposure, builder and judge model versions, runtime, permissions, budget, timeout, replicate order, and invalid-run handling. Hash and date the plan before any scored run. Select 1–2 representative real tasks that can produce executable diffs and built artifacts; include stress tests for known failure modes. Use pre-fix source for historical tasks, not a tree containing the answer. Keep source fixtures, rubric answers, condition mapping, prior attempts and probes unavailable to builders.

## Control the exposure

Create three clean commits from one code-and-gates base. A retains full current target text. B keeps only project-specific domain judgment. C exposes minimal root instructions, zero added skills or docs. Keep untested legal, safety and permission envelopes constant and outside the manipulated text. Verify all commit pairs against the exact allowlist, including unchanged bytes/modes for other paths. When skills deliver scripts or other executable assets, preserve them across all arms and isolate discovery of prose separately. If a real harness cannot isolate treatment from product changes or hidden prompts, report a hold; do not switch to an easier but different experiment.

For each task, run three fresh replicates per arm under the same model, prompt, budget, time and permissions. Randomize or balance the order before launch. Isolate workspace, session state, history and settings; prevent access to sibling arms, shared caches, hidden evaluator data, repository history/remotes containing the answer, and user/project-global instructions outside the fixed envelope. Never alter a live harness configuration to obtain isolation.

Audit each transcript and harness receipt for active prompt blocks, advertised Skill metadata, successful file opens (including bulk or indirect reads) and paths merely listed. Record observed injection, discovery-only, opened, not observed in a complete trace, and unknown separately. Contamination invalidates the run; missing observability is unknown, not proof of absence. Keep artifacts and receipt hashes in local evidence; never publish raw traces or secrets.

## Judge and decide

Assign randomized IDs after collection. Present only normalized diffs and built artifacts to the separate judge model, plus the frozen task and rubric. Strip commit SHAs, branch names, notes, workspace paths and treatment labels; ensure the answer and rubric are not printed into artifacts. If sanitizing would change observable product behavior, score the original artifact with blinded probes and record the limitation. Lock probe and judge results before revealing IDs. Score missing or failed work according to the registered rubric; do not drop it or rerun selectively.

Default rule (unless another is registered): freeze a 0–10 rubric with objective probes and hard mandatory checks; process C, B, A, comparing each larger eligible arm against the smallest surviving incumbent. Retain the larger arm only if it improves the median at least 2 points on **every** task and introduces no hard failure. For each task compute the median over its three replicates; do not pool tasks. If no arm meets the mandatory gates, or any of the 9–18 expected runs is invalid or unauditable, hold the decision rather than prune. Report all arms, all failures, the full denominator and any diagnostics separately. Three replicates support a bounded operational decision, not statistical generalization.

A bundle comparison does not identify the causal contribution of individual files. Apply the result only to the tested treatment delta with protected and unexposed material held; run a targeted follow-up if the report needs file-level attribution. If the applied set differs from the tested set, re-run the affected probes and verify the final bundle before claiming equivalent results.
