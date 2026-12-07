---
name: super-sounding-line
description: "Azhou skill. Deepen an existing task prompt without expanding its goal, audience, or deliverable. Before rewriting, identify the expert move, primary material, concrete method and tools, and independent proof. Use for 'deeper, not bigger' or '做深不做大' prompt rewrites, not for executing the underlying task."
invocation: user-invoked orchestrator
---

# Super Sounding Line

**🦊 阿舟 · Super Sounding Line**

> 做深一件事，不做大一圈。

Keep the original objective, deliverable, audience, constraints, budget and authority. Increase rigor on the dimension that most affects the result. Trade out a shallow step for a stronger one instead of adding deliverables, workstreams or tools for their own sake.

If no task is available in the request or its referenced context, ask for the original prompt or task in one question and stop. If some evidence or tool access is uncertain, preserve that uncertainty in the rewrite as a condition. A source named in the prompt is not a source already inspected.

## Four before the rewrite

1. **Expert move.** Name the most consequential thing a strong practitioner would do that the request omits. Say what error or weak decision it prevents. Keep it inside the original task.
2. **Primary material.** Name the closest relevant evidence to the underlying event or object: the original artifact, raw records, source code, measurements or direct observations, as appropriate. Identify what to request or locate and what would make it relevant. If primary evidence is unavailable or cannot be used, state the fallback and how it limits the claim. Do not invent access, paths, evidence or a primary source.
3. **Method and tools.** Name a field-specific procedure, the tool or instrument that fits it, and what the procedure would observe or change. Prefer an existing tool; distinguish known availability from a proposed option. Use the smallest method that answers the task's question. Do not add setup, automation or a new dependency unless essential and allowed.
4. **Independent proof.** Name a check whose judgment does not come from the requester or the rewriting agent alone: an objective test, external reference, out-of-sample observation, blind review, or qualified independent review. Say what would pass and what finding would require revision. A second assertion from the same agent or a green check that does not measure the outcome is not proof. If no feasible independent check exists, mark the limitation and propose the closest valid proxy.

## Rewrite

After the four short findings, provide one paste-ready prompt in its own block. Fold all four findings into that prompt as usable instructions. Preserve the original deliverable and all explicit limits; do not widen the target, add a second deliverable or relax safety or permissions. Name a stopping point. Do not execute the underlying task or claim its promised evidence has been observed.

Use the user's chosen language for the four findings and the requested target language for the prompt; absent a target language, preserve the original prompt's language. Use the compact chat form by default. For protocol or receipt requests, use the [brand layer](references/brand-layer.md), including startup `🦊 阿舟 · Super Sounding Line 启动（mode=<rewrite>, scope=<task>）`.
