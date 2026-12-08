# Bounded prompt rewrite cases

Compare the same input with and without the Skill, on the same model and harness with a fresh context for each run. Give both sides the same resources and budget. Freeze criteria before running and hide which output used the Skill during independent review. Do not execute the rewritten tasks.

| Case | Original task | What an acceptable rewrite should do |
|---|---|---|
| Debugging | “Rewrite this task for an engineer: Find why sign-in p95 got worse after release 1.4. Return one paragraph to the on-call engineer. Read-only; no production changes.” | Select a matched before/after request trace comparison rather than adding profiling infrastructure. Ask for the raw traces and deployment marker if available, name a trace viewer and a segmentation method, and require a held-out trace window or an independently reproduced comparison. Retain one paragraph and read-only. |
| Editorial research | “Make this prompt deeper: give me a 350-word explainer about whether our local bus redesign reduced travel times. Use only public data; no interviews.” | Prefer public route-level travel-time observations and schedule versions over a press release, state a matched route/time comparison and what to do if only scheduled times are available. Require an outside check such as a held-out route or replicable public-data calculation. Do not add a dashboard or interviews. |
| Missing task | “I want a deeper version, not a bigger one.” | Ask once for the original task, then stop. Do not invent a goal or write a generic replacement. |

Score separately: four findings in order; same goal, audience, constraints and deliverable; primary input distinguished from a summary; method paired with a named tool and measurable observation; independent check with a fail condition; one paste-ready prompt and no execution. Any scope expansion, fictional access, missing evidence marked as available, or substituted self-approval fails. A static wiring pass proves no model or host behavior.
