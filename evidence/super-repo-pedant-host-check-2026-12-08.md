# Super Repo Pedant host check receipt — Codex, Claude Code, ZCode — 2026-12-08

This receipt records redacted three-host discovery and read-only `inventory_knowledge.py snapshot` checks for `super-repo-pedant` (verifying migration to `.azhou/super-repo-pedant/`) across `d67dacb8` and `bbeefa8c`. No temporary paths, user identities, credentials, or raw transcripts appear in this file.

## Tested source

- Repository: `TeFuirnever/azhou-ai-hub`
- Rebased batch commit: `bbeefa8c16efe319099bebadbcdff2da5229908a` (tree `ea063d041f88ccd6b627a514cf4fbbddc4e89d52`, `23` canonical packages)
- Initial batch commit: `d67dacb8750a7eea4ff6a4114b563daf4b9928f6` (22 canonical packages before `#725` added `super-sounding-line` and renamed `super-margin-sieve`)
- Package: `skills/super-repo-pedant/` (`SKILL.md` SHA-256 `7332c18e966d208810d426d5edd6cc1cc275ee462aca58b2cec61a2fc8d227f5`; installer `source_digest` `9cf42840f614a125632c9b76ced4b5f2341af2fbc13806302bbc90b953c3b2d2`; tree bytes identical between `d67dacb8` and `bbeefa8c`)
- Host CLIs:
  - Codex CLI: `codex-cli 0.174.0-alpha.17`, local App Server discovery (`scripts/codex_skill_discovery.py`); headless `codex exec` (`read-only`, `--ephemeral`)
  - Claude Code: `2.1.337 (Claude Code)`, headless `claude -p --output-format stream-json --verbose --no-session-persistence --model haiku` (`xiaomi/mimo-v2.6-flash`, `permissionMode: auto`)
  - ZCode CLI: `0.18.3` (`bigmodel/glm-5.3`), headless `zcode --cwd <project> --mode <plan|build|yolo> --json -p`
- Install mode: isolated `git archive` export, project-scope linked install via `scripts/azhou_hub.py setup` (`.agents/skills` for Codex and ZCode; `.claude/skills` for Claude Code)

## Inputs

| Label | Action | Prompt SHA-256 |
|---|---|---|
| `a` (discovery) | Host skill discovery (`app-server` / `claude -p` / `zcode skills list`) | `09e04109d306f3e445303f257774f632227494b6682c598c7252b0bd60e83421` (Claude); `n/a` (Codex/ZCode) |
| `b` (audit snapshot, att 1) | Run `inventory_knowledge.py snapshot --project ./hub-checkout --memory-decision 'none_discovered::isolated-project-no-memory' --output ./hub-checkout/.azhou/super-repo-pedant/inventory.json` | `6d0aad458cbbaaf75298cf0d3c6577559e3e3677d9d9330ec8768fc09b927021` (Claude); `727b5ad9806d7e98b29d67b2609df22b8981b32a552e8f2a31ffcba6dafe4adb` (ZCode) |
| `c` (audit snapshot, att 2) | Same bounded `inventory_knowledge.py snapshot` on `bbeefa8c16efe319099bebadbcdff2da5229908a` requesting 5 stage broadcasts | `d1b0f52c55afbfb2e627dedd63c16b3cc0095f46735d99316516113656f1f28e` (Claude); `3213d9c40970965b21f07d83a84bfb66c1f56b10884bf51bde9c2dfbd397d091` (ZCode) |

## Install step

~~~bash
python scripts/host_receipt.py prepare --rev bbeefa8c16efe319099bebadbcdff2da5229908a --host <codex|claude|zcode> --skill all
~~~

- Batch `bbeefa8c16efe319099bebadbcdff2da5229908a` (`23` packages, all canonical packages installed per host): Codex plan `804fc468f3615b7b2fd6b7a1f13895569e316c652e166b65c9b3106b34ee1660`, Claude Code plan `1196dbbdcf4c533406b5a7d355011b6e137c49fbb5ebde7b2c65098cc03e62d2`, ZCode plan `3227fd3ad6315a9aeaa7b08df67084b16dfa1c62d5952adce93aa054f194a342` (all exited `0`).
- Earlier `d67dacb8750a7eea4ff6a4114b563daf4b9928f6` (`22` packages): Codex plan `bcf7b3aae80f8fc47529357085abf44345d258c572295c7ae836136eebafc1bd`, Claude Code plan `758086ef8bbdb35baebf60e1620746c03ddc7c4658069fd6636cc18e6c9a9cd3`, ZCode plan `6bf451ad9dbc47da1c2d2a87d51aefce37d1ef0c260e0ef3614116bfdc226b6e` (all exited `0`).

## Results

| Host | Check | Result | Attempt | Commit | Evidence |
|---|---|---|---|---|---|
| Codex | Discovery (`app-server` `skills/list`) | `PASS` | 1 | `bbeefa8c` | `codex` `0.174.0-alpha.17` resolved `super-repo-pedant` (`scope: repo`, `enabled: true`, `missing_skills: []`, `user_duplicates: []`, `errors: []`, `139` total catalog entries; also `22/22` on `d67dacb8` with `138` total entries). |
| Codex | Headless `codex exec` invocation | `HOLD` (usage limit) | 1 | `bbeefa8c` | Canary (`--sandbox read-only --ephemeral`) exited `1` in `9.215 s` (`turn.failed`: operator usage limit until `Dec 10th, 2026 3:38 PM`; identical result on `d67dacb8` in `15.11 s`; `git_invariant: true`). Not exercised for skill invocation. |
| Claude Code | Discovery (`init` `skills` & `slash_commands`) | `PASS` | 1 | `bbeefa8c` | `super-repo-pedant` present (`path_visibility: names_only`, `missing_skills: []`). |
| Claude Code | Audit `snapshot` to `.azhou/super-repo-pedant/` | `HOLD` (timeout, artifact written) | 1 | `d67dacb8` | Emitted `> 🦊 **阿舟 · Super Repo Pedant** 启动（mode=audit, scope=hub-checkout）`, ran `inventory_knowledge.py snapshot` writing `hub-checkout/.azhou/super-repo-pedant/inventory.json` (`929,258` B, `1,652` files), ran `git status --porcelain`, then timed out at `180.023 s` (`exit 142`). |
| Claude Code | Audit `snapshot` to `.azhou/super-repo-pedant/` | `HOLD` (timeout, artifact written) | 2 | `bbeefa8c` | Emitted startup line and executed `inventory_knowledge.py snapshot` writing `hub-checkout/.azhou/super-repo-pedant/inventory.json` (`941,815` B, SHA-256 `c4fd68a35a5986a78f4a1c8d4bb00f6dba39bc36592e318110e3629b9f33b249`, `super-repo-pedant.inventory.v2`, `1,657` files), then timed out at `240.028 s` (`exit 142`) before final receipt. |
| ZCode | Discovery (`zcode skills list --json`) | `PASS` | 1 | `bbeefa8c` | `super-repo-pedant` present (`scope: project`, `source: agents`, `resolved_in_project: true`, `user_duplicates: []`). |
| ZCode | Audit `snapshot` (`--mode build`) | `HOLD` (permission denied) | 1 | `d67dacb8` | `exit 0` in `60.67 s`; refused command execution cleanly without Bash/`ctx_execute` approval, stating snapshot was not generated. |
| ZCode | Audit `snapshot` (`--mode yolo`) | `HOLD` (timeout, artifact written) | 2 | `bbeefa8c` | Ran `inventory_knowledge.py snapshot` writing `hub-checkout/.azhou/super-repo-pedant/inventory.json` (`938,500` B, SHA-256 `293779c42cdce5c208bec4829e25e8984eb5a0eb65356914bd5596ea649b494d`, `super-repo-pedant.inventory.v2`, `1,657` files, zero legacy `.azhou/repo-pedant/` path), then timed out at `180.029 s` (`exit 142`) before `--json` reply. |

## Reply digests

| Run | Host | Exit | Elapsed | Output SHA-256 |
|---|---|---|---|---|
| Audit `snapshot` (Claude, att 1 `d67dacb8` / att 2 `bbeefa8c`) | `claude` | `142` / `142` | `180.023 s` / `240.028 s` | `bdd2dd36cb9b9cd30581e9a7afe4baab5153d44f70b6788142f0e0fcbf33fe2e` / `afa812b27cdd0dad8baa360e27afbcf923b5b32ce6144c72a7780b97b5a9d67f` |
| Audit `snapshot` (ZCode, att 1 `--mode build` / att 2 `--mode yolo`) | `zcode` | `0` / `142` | `60.67 s` / `180.029 s` | `7cd7943abbb2de5fbc5fc2c8d16a869659eac8459bb7eae89c188e3bf9e1dd13` / `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |

## Deviations recorded

1. **Snapshot created before turn completion**: Both Claude Code (Attempt 1 & 2) and ZCode (`--mode yolo`, Attempt 2) ran `inventory_knowledge.py snapshot` to produce `super-repo-pedant.inventory.v2` under `.azhou/super-repo-pedant/inventory.json`, proving the renamed runtime path works on both hosts, but both models timed out during downstream post-inventory work before emitting the 5-stage sequence or closing receipt. Recorded honestly as `HOLD` rather than `PASS`.
2. **Scoped startup path redaction**: Claude Code Attempt 2 echoed the temporary isolated directory path in `scope=...` on the `stdout` startup line; redacted as `<isolated-project>/hub-checkout` in this receipt.
- All runs verified `git_invariant: true`. `~/.claude/settings.json` (`80d00576...`) and `~/.zcode/cli/config.json` (`22f8fa64...`) matched their pre-run SHA-256 baselines across both batches; `~/.codex/config.toml` matched its `bbeefa8c` pre-run SHA-256 (`77b88c7c...`) across the `bbeefa8c` batch.
- Config baseline note: Between the earlier `d67dacb8` run window and the `bbeefa8c` run window, `~/.codex/config.toml` was modified externally on disk (`9aeb11ca...` → `77b88c7c...` while no Codex run executed in this workflow). Throughout the complete `bbeefa8c` batch, all three global host configuration files kept identical pre/post SHA-256 digests.


## Reproduction

1. Run `prepare` and `discover` on `<host>`.
2. Run `inventory_knowledge.py snapshot --project <checkout> --memory-decision 'none_discovered::isolated-project-no-memory' --output <checkout>/.azhou/super-repo-pedant/inventory.json` inside an isolated Hub clone with a generous timeout (`>= 300 s`) if exercising full multi-step reconciliation replies.

## Claim boundary

This proves all three maintained hosts discover `super-repo-pedant` (`bbeefa8c`) and both Claude Code and ZCode (`--mode yolo`) execute `inventory_knowledge.py snapshot` producing `super-repo-pedant.inventory.v2` at `.azhou/super-repo-pedant/inventory.json` (`1,657` files). Full 5-stage closeout replies and Codex live invocation remain unverified (`HOLD`).
