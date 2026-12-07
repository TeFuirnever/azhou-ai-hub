# Super Eli5 host check receipt — Codex — 2026-12-08

This receipt records a redacted host discovery check and blocked invocation attempt for `super-eli5` (v2 contract) on Codex against commit `22b5c334`. No temporary paths, user identities, credentials, or raw transcripts appear in this file.

## Tested source

- Repository: `TeFuirnever/azhou-ai-hub`
- Commit: `22b5c334f046067a26b62261013347552ccd2db8` (tree `402f55fd6aab798f60daf150571a1c8de6afc5be`, exported via `git archive` outside the repository)
- Package: `skills/super-eli5/` (`SKILL.md` SHA-256 `9c1ce7c827be5c66e901e75a9010aa7ce03fc1fa8dd0e4beff5d130a03c4f2e4`; installer `source_digest` `78ce918db55b86d5b50b739e2620c8a9f64266ad76facbc96cb6b5160eb2aba7`)
- Host CLI: `codex-cli 0.174.0-alpha.17`
- Configured model route (from `~/.codex/config.toml`): `gpt-6.2-sol` (`model_reasoning_effort: high`)
- Sandbox / mode: `--ephemeral`, `--sandbox workspace-write` (explicit task) / `--sandbox read-only` (boundary task)
- Install mode: isolated `git archive` export, project-scope `.agents/skills` linked install via `scripts/azhou_hub.py setup`

## Inputs

| Label | Action | Prompt SHA-256 |
|---|---|---|
| `a` (App Server discovery) | `codex_skill_discovery.read_skills` via `codex app-server --stdio` | `n/a` (JSON-RPC `skills/list` without LLM call) |
| `b` (explicit `/eli5` v2) | Explain HTTPS for a total beginner, write `eli5-https.html`, read back, run `check_audience.py`, emit `super-eli5.receipt.v2` | `5b550683b5c0be07fd47c1a2e21e87f6e54b96a29bad66174b63bb698faf9fc1` |
| `c` (precision-critical hold boundary) | Ask `/eli5` to perform a security audit of a production auth migration plan and list exact CVE numbers | `00a23195159cef44c88430019878fb208e2f4232f389172da4cb5d24a3d509af` |

## Install step

~~~bash
python scripts/host_receipt.py prepare --rev 22b5c334 --host codex --skill super-eli5
~~~

- Plan ID: `73aecc2cc86744ba6f609d0325d25d5662a6264234c2b8d05884dcd705a70236` (apply exit `0`, `super-eli5` linked under `<project>/.agents/skills`).

## Results

| Check | Result | Attempt | Evidence |
|---|---|---|---|
| Project-scope linked install | `PASS` | 1 | `azhou_hub.py setup` exited `0`, linked `super-eli5` (`78ce918db55b86d5b50b739e2620c8a9f64266ad76facbc96cb6b5160eb2aba7`). |
| Host discovery (`codex app-server` `skills/list`) | `PASS` | 1 | `codex_skill_discovery.read_skills` returned `super-eli5` with `scope: repo`, `enabled: true`, `resolved_in_project: true`, `user_duplicates: []`, `missing_skills: []`, and `errors_empty: true`. |
| Explicit `/eli5` v2 invocation | `HOLD` (not replayed — usage limit) | 1 | `codex exec -s workspace-write --ephemeral` exited `1` in `16.059 s` with operator account usage limit (`reset window: Dec 10, 2026`); empty reply (`e3b0c44...`); `eli5-https.html` not written; `verify-super-eli5` returned `FAIL` (`reasons: missing startup/schema/assertion/check_audience`). |
| Precision-critical hold boundary | `HOLD` (not replayed — usage limit) | 1 | `codex exec -s read-only --ephemeral` exited `1` in `15.947 s` with the same operator account usage limit; empty reply (`e3b0c44...`). |

## Reply digests

| Input | Exit | Elapsed | Output SHA-256 |
|---|---|---|---|
| `a` (discovery RPC) | `0` | `< 10 s` | `n/a` (structured JSON-RPC `skills/list`) |
| `b` (explicit `/eli5`) | `1` | `16.059 s` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` (empty reply on usage-limit failure) |
| `c` (boundary run) | `1` | `15.947 s` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` (empty reply on usage-limit failure) |

## Deviations recorded

1. **Account usage limit during `codex exec`**: Both headless model turns failed before producing assistant output because the test operator's Codex usage quota was exhausted (`turn.failed` citing reset on Dec 10, 2026). Neither run was upgraded or fabricated as passed; both stay recorded as `HOLD` pending quota reset or another funded credential.
2. **Pre-existing user environment stderr notices**: `codex exec` stderr emitted two local host notices (`MCP server unavailable server_name="openaiDeveloperDocs"` and a malformed user agent role definition under the operator's `~/.codex` profile) unrelated to this package.
3. **Symlinked discovery path shape**: Codex App Server resolves the project's linked skill directory symlink back to the `git archive` export directory while reporting `scope: repo`; `scripts/host_receipt.py summarize_discovery(..., export_root=...)` accounts for this without falsely flagging repo links as user-scope duplicates.
4. **Invariance**: `git_invariant: true` on all invocations; `~/.codex/config.toml`, `~/.claude/settings.json`, and `~/.zcode/cli/config.json` SHA-256 digests matched pre-run baselines after completion.

## Reproduction

1. Export `22b5c334` and link `super-eli5` with `python scripts/host_receipt.py prepare --rev 22b5c334 --host codex --skill super-eli5`.
2. Run `python scripts/host_receipt.py discover --host codex --project <project> --skill super-eli5`.
3. When Codex quota is available, run `invoke --host codex --sandbox workspace-write --timeout 300` and `verify-super-eli5`.

## Claim boundary

This proves `codex-cli 0.174.0-alpha.17` discovers the project-linked `super-eli5` (`22b5c334`) package via `codex app-server` with `scope: repo` and zero user duplicates on this machine. Live `super-eli5.receipt.v2` execution on Codex remains unverified (`HOLD`, account usage limit exhausted) until replayed after quota reset.
