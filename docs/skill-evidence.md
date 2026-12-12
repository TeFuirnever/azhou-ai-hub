# Skill verification

Use the [support matrix](support-matrix.md) for host-specific discovery, invocation and integrations. The entries below describe what each package verifies.

| Skill | Verification basis |
|---|---|
| [Azhou Info](../skills/super-azhou-info/SKILL.md) | Stable `info`/`version` JSON contracts; read-only checks. [2026-12-08 host check](../evidence/foundation-discovery-invocation-hosts-2026-12-08.md) · [2026-12-08 ZCode package load](../evidence/canonical-skill-load-zcode-2026-12-08.md). |
| [Azhou Doctor](../skills/super-azhou-doctor/SKILL.md) | Package and host checks do not auto-repair; Treehouse lease checks read existing state and Git registration, with regression tests for unchanged pool state and malformed evidence. See [Treehouse diagnostics](foundations.md#treehouse-diagnostics). [2026-12-08 host check](../evidence/foundation-discovery-invocation-hosts-2026-12-08.md). |
| [Azhou Setup](../skills/super-azhou-setup/SKILL.md) | Dry-run-first setup; mutation lock, identity guards and rollback regressions. [2026-12-08 host check](../evidence/foundation-discovery-invocation-hosts-2026-12-08.md). |
| [Azhou Verify](../skills/super-azhou-verify/SKILL.md) | Repository policy, retired-surface reverse scan, unit, package manifest/lifecycle, benchmark-integrity, wiring-integrity and whitespace gates. [2026-12-08 host check](../evidence/foundation-discovery-invocation-hosts-2026-12-08.md). |
| [Super Repo Pedant](../skills/super-repo-pedant/SKILL.md) | All 28 capabilities of the upstream `neat-freak` baseline ([Khazix-Skills](../THIRD_PARTY_NOTICES.md#super-repo-pedant-baseline)) accounted; 4 registered behavior cases. [2026-12-08 host check](../evidence/super-repo-pedant-host-check-2026-12-08.md). |
| [Excalidraw Diagram](../skills/super-excalidraw-diagram/SKILL.md) | 5 frozen benchmark cases; deterministic style/scene/overlap gates. [2026-12-08 host check](../evidence/super-excalidraw-diagram-host-check-2026-12-08.md). |
| [Eli5](../skills/super-eli5/SKILL.md) | Upstream behavior sentence pinned (SHA-256); no behavior benchmark. 2026-12-08 v2 host checks: [Claude Code](../evidence/super-eli5-host-check-claude-2026-12-08.md) · [Codex](../evidence/super-eli5-host-check-codex-2026-12-08.md) · [ZCode](../evidence/super-eli5-host-check-zcode-2026-12-08.md). |
| [Ask Azhou](../skills/super-ask-azhou/SKILL.md) | Routing-map parity gate with a negative control. [2026-12-08 host check](../evidence/super-ask-azhou-host-check-2026-12-08.md). |
| [Arch Doc](../skills/super-arch-doc/SKILL.md) | Deterministic scaffold, closing-gate checker and golden case. [2026-12-08 host check](../evidence/super-arch-doc-host-check-2026-12-08.md). |
| [Session Insights](../skills/super-session-insights/SKILL.md) | Synthetic-store wiring suite; reflection contract checks. |
| [ASD-STE100](../skills/super-asd-ste100/SKILL.md) | Pinned upstream (SHA-256); deterministic `ste-lint.py` gate. [2026-12-08 host check](../evidence/super-asd-ste100-host-check-2026-12-08.md). |
| [Archify](../skills/super-archify/SKILL.md) | Upstream v3.3.5 alignment (git tag and per-file hashes; unchanged Apache-2.0 and retained MIT notices); ten local CLI render checks and a Chrome architecture finalize. Earlier host observations below remain revision-specific. [2026-12-08 host check](../evidence/super-archify-host-check-2026-12-08.md). |
| [Lavish](../skills/super-lavish/SKILL.md) | Locked upstream release (SHA-256 + npm pins); integrity tests. [2026-12-08 host check](../evidence/super-lavish-host-check-2026-12-08.md). |
| [Imagegen](../skills/super-imagegen/SKILL.md) | Contract-only package; baseline hashes pinned; fails closed. [2026-12-08 host check](../evidence/super-imagegen-host-check-2026-12-08.md). |
| [Super Margin Sieve](../skills/super-margin-sieve/SKILL.md) | [Bounded task contract](../benchmarks/super-margin-sieve/README.md); ratchet unit checks; isolated Codex discovery; exploratory Kimi Code read-only audit and independent patch check. Model count and baseline wording remain unverified for use without the scanner. |
| [Super Agent Cast](../skills/super-agent-cast/SKILL.md) | [Package wiring](../benchmarks/super-agent-cast/README.md); provider execution and native support are not claimed. |
| [Super Sounding Line](../skills/super-sounding-line/SKILL.md) | [Bounded task contract](../benchmarks/super-sounding-line/README.md); deterministic wiring only. No host or paired behavior claim. |
| [Super Ink Scale](../skills/super-ink-scale/SKILL.md) | [Deterministic inventory and pruning wiring](../benchmarks/super-ink-scale/README.md). [Bounded Kimi Code smoke](../evidence/super-ink-scale-host-check-2026-12-10.md); no paired model-effect claim. |
| [Rederive](../skills/super-rederive/SKILL.md) | Pinned upstream (SHA-256); exploratory observation only. [2026-12-08 host check](../evidence/super-rederive-host-check-2026-12-08.md). |
| [i-have-adhd](../skills/super-i-have-adhd/SKILL.md) | Frozen upstream (SHA-256); verbatim body; integrity tests. [2026-12-08 host check](../evidence/super-i-have-adhd-host-check-2026-12-08.md). |
| [Gh Axi](../skills/super-gh-axi/SKILL.md) | Locked upstream release (SHA-256 + npm pins); integrity tests. [2026-12-08 host check](../evidence/super-gh-axi-host-check-2026-12-08.md). |
| [Diagram Design](../skills/super-diagram-design/SKILL.md) | Vendored upstream (commit pin + per-file SHA-256); packaged `self_check.py` gate. [2026-12-08 host check](../evidence/super-diagram-design-host-check-2026-12-08.md). |
| [Frontend Design](../skills/super-frontend-design/SKILL.md) | Faithfully adopted from anthropics/skills at the pinned commit with the upstream guidance body preserved verbatim, the Apache-2.0 license vendored byte-identical, and SHA-256 integrity tests. No behavior benchmark yet. [2026-12-08 host check](../evidence/super-frontend-design-host-check-2026-12-08.md). |
| [Brainstorming](../skills/super-brainstorming/SKILL.md) | Adapted from obra/superpowers at the pinned tag with six recorded deltas, per-file upstream SHA-256 anchors, and integrity tests. No behavior benchmark yet. [2026-12-08 host check](../evidence/super-brainstorming-host-check-2026-12-08.md). |

See the [evaluation contract](eval-case-contract.md), [per-skill platform view](skill-platform-view.md), and [third-party notices](../THIRD_PARTY_NOTICES.md).
