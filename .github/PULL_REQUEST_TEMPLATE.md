## Outcome

<!-- What real task or failure does this PR resolve? For approved agent-authored Hub PRs, follow the Maker’s Mark creation workflow in CONTRIBUTING.md before submitting the complete body. -->

## Scope and risk

- Affected skill/contract:
- Breaking change: yes / no
- Security, privacy, permission, deletion, or publication impact:
- Rollback:

## Evidence

- Regression or issue:
- Deterministic commands and results:
- [Experience review](https://github.com/TeFuirnever/azhou-ai-hub/blob/main/docs/principles.md#上线前体验复核) for user-visible website, Skill, or CLI changes:
  <!-- List the entry points, scenarios, and observed results. -->
- Benchmark case / attempt:
- Human or visual reviewer:
- Paired votes when skill behavior changed:

## Checklist

- [ ] I ran <code>python scripts/verify.py</code> using the [contributor verification setup](https://github.com/TeFuirnever/azhou-ai-hub/blob/main/CONTRIBUTING.md#start).
- [ ] Runtime instructions and development-only benchmark material remain separate.
- [ ] Both READMEs/support docs reflect material product or compatibility changes.
- [ ] New dependencies or vendored assets include source, immutable version, license, notice, and update path.
- [ ] No secrets, raw private history, personal paths, identities, or unpublished assets entered Git.
- [ ] History observers/hooks do not mutate a live skill.
- [ ] Exact-diff human approval remains required for a history-derived promotion.
