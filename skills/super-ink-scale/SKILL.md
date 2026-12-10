---
name: super-ink-scale
description: "Azhou skill. Audit repository instructions for agents, replace enforceable claims with executable checks, and run blinded text-only ablations before pruning the rest. Use for explicit audits of AGENTS.md, agent rules, skill prose, or agent-facing specs."
invocation: user-invoked orchestrator
---

# Super Ink Scale

**🦊 阿舟 · Super Ink Scale**

> 给每条指令称重，让证据决定去留。

Start with `🦊 阿舟 · Super Ink Scale 启动（mode=<audit|apply>, scope=<repo-or-path>）`. Default to audit; apply only to the authorized checkout and surfaces. Follow [stage events and receipt](references/brand-layer.md). This is not a source-comment audit or a mandate to delete human-facing documentation.

1. **Inventory at a pinned revision.** Start with the [read-only manifest](references/setup.md), then enumerate tracked AGENTS.md, CLAUDE.md, host rules, Skill files and agent-facing architecture/spec prose, including nested and linked instruction surfaces. Record path, byte size, role (auto-loaded, discoverable, or on demand), and claim-level source spans. Classify every claim as duplicate of code/types, mechanically enforceable, or irreducible judgment. Record excluded paths and holds separately. Protect legal/safety requirements, historical ADRs, upstream bytes, human-facing docs and executable Skill assets. Do not follow links outside scope or read secrets.
2. **Enforce first.** Prefer architecture or types, then a targeted lint or regression test. Bind each deleted rule to authoritative code or to a gate that fails on a real counterexample and passes after the fix through the normal CI entry. Full and reduced variants share exactly the same gates and implementation. Do not delete setup/discovery instructions simply because a gate tests runtime behavior.
3. **Measure residual text.** For navigation tasks, use the [read-only wayfinding gateway](references/setup.md#wayfinding-gateway) to resolve root-relative paths and verify actual source reads before accepting a handoff. Follow the [blinded protocol](references/blinded-ablation.md). Freeze 1–2 real tasks, stress probes, rubric and pruning rule first. Run 3 fresh sessions per task per condition: full, domain-only, minimal-root/no-extras. Grade anonymous diffs and built artifacts using automated probes and a separate judge model. Audit injection, discovery and file access independently of scoring. Incomplete or contaminated runs cannot support pruning.
4. **Report and prune.** Report per-case scores, hard failures, reads and injected context, bytes and measured tokens, counterexamples, and what helped or hurt. Apply the preregistered rule only to tested bundles and within scope. A file not observed in a trace is not automatically useless. Preserve unresolved or unexposed claims for targeted follow-up. Convert recurring verified failure modes into checks before adding prose.
