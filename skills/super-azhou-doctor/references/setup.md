# Azhou Doctor setup and compatibility

## Requirements

- An Azhou AI Hub checkout containing `scripts/azhou_hub.py` and `docs/skill-standard.md`.
- Python 3.11 or newer.
- Git for revision/worktree diagnostics.
- A Codex CLI with App Server `skills/list` for the optional `--codex-project` probe.
- Treehouse 2.3.0 or newer only when `--treehouse-root` is requested.

This Skill is harness-neutral and does not bundle or install the repository-level Foundation CLI. Install the same Skill directory into any Agent Skills-compatible root, then invoke it while working in the checkout or provide the checkout path explicitly. It does not infer Codex, Claude Code, zcode, or another harness root.

## Smoke check

~~~bash
python scripts/azhou_hub.py doctor --json
~~~

For missing or disabled Codex Skills, use `doctor --codex-project <absolute-project-path> --skill <canonical-name> --json`. It reports Codex discovery for the selected project. Verify real use in a new chat in that same project.

Use the parent of `skills/` as `--host-root` for the read-only migration scan. A missing referenced directory can fail; a matching old name is informational and does not establish install ownership. See [host install migration](host-migration.md).

Doctor never calls Treehouse `status`, `get`, `return`, `prune`, or `destroy`, and it never repairs package or harness state. Its optional `--treehouse-root` probe reads recorded state and checks Git registration and the seed-inventory digest where applicable. The digest does not authenticate the lease identity, and the probe cannot establish a live writer lock. See the [Skill workflow](../SKILL.md) and the Hub's [Treehouse diagnostics](https://github.com/TeFuirnever/azhou-ai-hub/blob/main/docs/foundations.md#treehouse-diagnostics).
