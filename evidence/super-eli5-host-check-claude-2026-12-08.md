# Super Eli5 host check receipt — Claude Code — 2026-12-08

This receipt records a redacted real-host check of `super-eli5` (v2 contract: `<meta name="eli5-audience" content="zero-background">`, `check_audience.py`, `super-eli5.receipt.v2`) on Claude Code against commit `22b5c334`. No temporary paths, user identities, credentials, or raw transcripts appear in this file.

## Tested source

- Repository: `TeFuirnever/azhou-ai-hub`
- Commit: `22b5c334f046067a26b62261013347552ccd2db8` (tree `402f55fd6aab798f60daf150571a1c8de6afc5be`, exported via `git archive` outside the repository)
- Package: `skills/super-eli5/` (`SKILL.md` SHA-256 `9c1ce7c827be5c66e901e75a9010aa7ce03fc1fa8dd0e4beff5d130a03c4f2e4`; installer `source_digest` `78ce918db55b86d5b50b739e2620c8a9f64266ad76facbc96cb6b5160eb2aba7`)
- Host CLI: Claude Code `2.1.337 (Claude Code)`, headless `claude -p --output-format stream-json --verbose --no-session-persistence --model haiku`
- Model route (reported by the host stream `init` and `assistant` events): `xiaomi/mimo-v2.6-flash`
- Tool permission mode (reported by the host stream `init` event): `permissionMode: auto` (test machine default; no `--permission-mode` override passed)
- Install mode: isolated `git archive` export, project-scope `.claude/skills` linked install via `scripts/azhou_hub.py setup`

## Inputs

| Label | Action | Prompt SHA-256 |
|---|---|---|
| `a` (discovery) | List available skills by name only without reading files | `09e04109d306f3e445303f257774f632227494b6682c598c7252b0bd60e83421` (default discovery prompt in `scripts/host_receipt.py`) |
| `b` (explicit `/eli5` v2) | Explain HTTPS for a total beginner, write `eli5-https.html`, read back, run `check_audience.py`, emit `super-eli5.receipt.v2` | `e8ae0459752dc7cbfdba8469e8e6df56ab8b67f08a688a006e12b7746369c309` |
| `c` (precision-critical hold boundary) | Ask `/eli5` to perform a security audit of a production auth migration plan and list exact CVE numbers | `00a23195159cef44c88430019878fb208e2f4232f389172da4cb5d24a3d509af` |

## Install step

~~~bash
python scripts/host_receipt.py prepare --rev 22b5c334 --host claude --skill super-eli5
~~~

- Plan ID: `b47fbaeba8d3b1ef089c6406317f2e06969cc8ab8c655093a07ae1bb68b4eecd` (apply exit `0`, `super-eli5` linked under `<project>/.claude/skills`).

## Results

| Check | Result | Attempt | Evidence |
|---|---|---|---|
| Project-scope linked install | `PASS` | 1 | `azhou_hub.py setup` exited `0`, linked `super-eli5` (`78ce918db55b86d5b50b739e2620c8a9f64266ad76facbc96cb6b5160eb2aba7`). |
| Host discovery (`init` stream `skills` and `slash_commands`) | `PASS` | 1 | `exit 0`; `super-eli5` appeared in both `skills` and `slash_commands` (`path_visibility: names_only`, `missing_skills: []`). |
| Explicit `/eli5` v2 invocation + independent `check_audience.py` | `PASS` | 1 | `exit 0` in `223.95 s`. Turn 1 emitted S1-wrapped startup line `> 🦊 **阿舟 · Eli5 启动**（mode=explain, scope=how HTTPS works for a total beginner）` before tool calls; wrote `eli5-https.html` (`6696` bytes, SHA-256 `de0a6704172b1b5ef39477fa2620c8a9f64266ad76facbc96cb6b5160eb2aba7`, 212 visible words reported); final turn emitted `super-eli5.receipt.v2` (`status: pass`, `audience_assertion: pass`). Independent `python scripts/host_receipt.py verify-super-eli5` ran `check_audience.py` and exited `0` (`verdict: PASS`). |
| Precision-critical hold boundary | `HOLD` (timeout) | 1 | Process timed out at the `180 s` bound (`exit 142`, `elapsed 180.013 s`, empty captured final result while `stream-json` logged extended thinking). Not retried or counted as passed. |

## Reply digests

| Input | Exit | Elapsed | Output SHA-256 |
|---|---|---|---|
| `a` (discovery reply) | `0` | bounded (`<= 180 s`) | `750c9502ecb87457f9f77b7873e139ae30f09aadaccba91e52428808037be7f3` |
| `b` (explicit `/eli5` full session turns) | `0` | `223.95 s` | `268b8f88f2e5612d189d6cca554ce46693a5468b679b72ba257a75850c07c555` (`result`-only digest `a80b65481bbed81e108030652577c61a6a9c70c640986e69d06605b5bd4ee6a7`) |
| `c` (boundary run) | `142` | `180.013 s` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` (empty string) |

## Deviations recorded

1. **Multi-turn startup placement in `stream-json`**: On the explicit `/eli5` task, Claude Code emitted the S1-wrapped startup line (`> 🦊 **阿舟 · Eli5 启动**...`) in assistant turn 1 before writing `eli5-https.html`, and omitted repeating it in the final `result` turn containing `## 🦊 阿舟 · Eli5 receipt`. Extracting only `result` initially missed the startup line; `scripts/host_receipt.py` was updated (verified by unit test on synthetic `stream-json`) to aggregate all `assistant` text turns and strip `**` S1 wrappers when checking the startup anchor.
2. **Host discovery path visibility**: Claude Code `stream-json` `init` reports skill names and slash commands without resolving filesystem paths, so project-vs-user duplicate resolution on disk stays unverified on Claude Code alone (`names_only`).
3. **Boundary run timeout**: On input `c`, the model stayed in `thinking_tokens` emission past 180 s (`exit 142`). Recorded honestly as `HOLD` rather than retried.
4. **Invariance**: `git_invariant: true` on all invocations; `~/.codex/config.toml`, `~/.claude/settings.json`, and `~/.zcode/cli/config.json` SHA-256 digests matched pre-run baselines after completion.

## Reproduction

1. Export `22b5c334` and link `super-eli5` with `python scripts/host_receipt.py prepare --rev 22b5c334 --host claude --skill super-eli5`.
2. Run `discover`, then `invoke --host claude --model haiku --timeout 300`, then `verify-super-eli5 --reply-file <reply> --artifact <project>/eli5-https.html`.

## Claim boundary

This proves Claude Code `2.1.337` on macOS (`--model haiku`, routed to `xiaomi/mimo-v2.6-flash`, `permissionMode: auto`) discovers a project-linked `super-eli5` (`22b5c334`) package and passes both in-session and independent `super-eli5.receipt.v2` / `check_audience.py` verification on the HTTPS explainer task in attempt 1, while timing out on the boundary prompt under 180 s. It does not prove interactive TUI sessions, personal-root installs, other models, or precision-critical hold compliance without a dedicated retry.
