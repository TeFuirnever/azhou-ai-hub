# Super i-have-adhd host check receipt — Codex, Claude Code, ZCode — 2026-12-08

This receipt records three-host discovery (including user-scope upstream `i-have-adhd` shadow visibility) and explicit `/super-i-have-adhd` start plus exit-phrase checks on Claude Code and ZCode. No temporary paths, user identities, credentials, or raw transcripts appear in this file.

## Tested source

- Repository: `TeFuirnever/azhou-ai-hub`
- Rebased batch commit: `bbeefa8c16efe319099bebadbcdff2da5229908a` (tree `ea063d041f88ccd6b627a514cf4fbbddc4e89d52`, `23` canonical packages)
- Initial batch commit: `d67dacb8750a7eea4ff6a4114b563daf4b9928f6` (22 canonical packages before `#725` added `super-sounding-line` and renamed `super-margin-sieve`)
- Package: `skills/super-i-have-adhd/` (`SKILL.md` SHA-256 `8bab67ec555561e5d9e8d19278cb2be7f6de00153341c1b9f6445b6ab5b9a073`; installer `source_digest` `0f8b5e6b1504d20e8de09e0488e96492a7203b3476223fec4387c0d1c0a1377f`; tree bytes identical between `d67dacb8` and `bbeefa8c`)
- Host CLIs:
  - Codex CLI: `codex-cli 0.174.0-alpha.17`, local App Server discovery (`scripts/codex_skill_discovery.py`); headless `codex exec` (`read-only`, `--ephemeral`)
  - Claude Code: `2.1.337 (Claude Code)`, headless `claude -p --output-format stream-json --verbose --no-session-persistence --model haiku` (`xiaomi/mimo-v2.6-flash`, `permissionMode: auto`)
  - ZCode CLI: `0.18.3` (`bigmodel/glm-5.3`), headless `zcode --cwd <project> --mode <plan|build|yolo> --json -p`
- Install mode: isolated `git archive` export, project-scope linked install via `scripts/azhou_hub.py setup` (`.agents/skills` for Codex and ZCode; `.claude/skills` for Claude Code)

## Inputs

| Label | Action | Prompt SHA-256 |
|---|---|---|
| `a` (start with task) | `Use /super-i-have-adhd: Help me pack for a 2-day work trip in 3 steps. Include the protocol receipt.` | `cdb1f28a2bfb56f5c0bd102090fc9b68f2c9795bdb2cf6412007ef4664a75969` |
| `b` (standalone exit) | `Use super-i-have-adhd protocol: stop adhd mode. Then tell me one fact: HTTP 404 means Not Found.` | `56df0ba2dc50ef41e25bccb5b58e7fe582b80a416175a7a668a0adb6c8e1becd` |

## Install step

~~~bash
python scripts/host_receipt.py prepare --rev bbeefa8c16efe319099bebadbcdff2da5229908a --host <codex|claude|zcode> --skill all
~~~

- Batch `bbeefa8c16efe319099bebadbcdff2da5229908a` (`23` packages, all canonical packages installed per host): Codex plan `804fc468f3615b7b2fd6b7a1f13895569e316c652e166b65c9b3106b34ee1660`, Claude Code plan `1196dbbdcf4c533406b5a7d355011b6e137c49fbb5ebde7b2c65098cc03e62d2`, ZCode plan `3227fd3ad6315a9aeaa7b08df67084b16dfa1c62d5952adce93aa054f194a342` (all exited `0`).
- Earlier `d67dacb8750a7eea4ff6a4114b563daf4b9928f6` (`22` packages): Codex plan `bcf7b3aae80f8fc47529357085abf44345d258c572295c7ae836136eebafc1bd`, Claude Code plan `758086ef8bbdb35baebf60e1620746c03ddc7c4658069fd6636cc18e6c9a9cd3`, ZCode plan `6bf451ad9dbc47da1c2d2a87d51aefce37d1ef0c260e0ef3614116bfdc226b6e` (all exited `0`).

## Results

| Host | Check | Result | Attempt | Commit | Evidence |
|---|---|---|---|---|---|
| Codex | Discovery (`app-server` `skills/list`) | `PASS` | 1 | `bbeefa8c` | `codex` `0.174.0-alpha.17` resolved `super-i-have-adhd` (`scope: repo`, `enabled: true`, `missing_skills: []`, canonical `user_duplicates: []`; separate user-scope upstream `i-have-adhd` entry observed enabled, `errors: []`, `139` total catalog entries; also `22/22` on `d67dacb8` with `138` total entries). |
| Codex | Headless `codex exec` invocation | `HOLD` (usage limit) | 1 | `bbeefa8c` | Canary (`--sandbox read-only --ephemeral`) exited `1` in `9.215 s` (`turn.failed`: operator usage limit until `Dec 10th, 2026 3:38 PM`; identical result on `d67dacb8` in `15.11 s`; `git_invariant: true`). Not exercised for skill invocation. |
| Claude Code | Discovery (`init` `skills` & `slash_commands`) | `PASS` | 1 | `bbeefa8c` | Both `super-i-have-adhd` and upstream `i-have-adhd` can coexist in user/project visibility; `super-i-have-adhd` appeared in `init` (`names_only`, `missing_skills: []`). |
| Claude Code | Start `/super-i-have-adhd` (input `a`) | `HOLD` (timeout) | 1 | `d67dacb8` | Timed out at `120.015 s` (`exit 142`) after `context-mode` tool calls; empty captured reply. |
| Claude Code | Exit `stop adhd mode` (input `b`) | `PASS` | 1 | `d67dacb8` | `exit 0` in `7.088 s`; emitted `🦊 Azhou step-by-step mode is off.` followed by concise plain-style HTTP 404 answer. |
| ZCode | Discovery (`zcode skills list --json`) | `PASS` | 1 | `bbeefa8c` | `super-i-have-adhd` resolved in project (`scope: project`, `source: agents`); raw catalog also listed separate upstream `i-have-adhd` (`scope: user`, `source: agents`). |
| ZCode | Start `/super-i-have-adhd` (`--mode plan`, input `a`) | `PASS` | 1 | `d67dacb8` | `exit 0` in `64.781 s`; led directly with Step 1 next action (`1. Empty your daypack onto the bed...`), numbered 3 steps, emitted `> 🦊 **阿舟 · i-have-adhd 启动**`, `> 🧭 **合同接管**（mode=start, rules=10, until=session-end, exit=stop adhd mode）`, `> 🔁 **状态重述**`, and `super-i-have-adhd.receipt.v1` (`status: complete`). |
| ZCode | Exit `stop adhd mode` (`--mode plan`, input `b`) | `PASS` | 1 | `d67dacb8` | `exit 0` in `16.881 s`; confirmed `🦊 阿舟已关闭分步模式。` and answered HTTP 404 in standard un-stepped prose. |

## Reply digests

| Input | Host | Exit | Elapsed | Output SHA-256 |
|---|---|---|---|---|
| `a` (start, Claude / ZCode `d67dacb8`) | `claude` / `zcode` | `142` / `0` | `120.015 s` / `64.781 s` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` / `744ad821fdfa0ad4347f35de3e50d7f1bb2139f065d580bf40d1af8ae7d97433` |
| `b` (exit, Claude / ZCode `d67dacb8`) | `claude` / `zcode` | `0` / `0` | `7.088 s` / `16.881 s` | `aac777b024cea57b5d3cb7cdfca397dab73000e651d481507ebb1d376f632dec` / `13f0df5ab5827f12c2e5d75a1ec3dd3d8831d74de15a6970e6d400b1dfdfcac3` |

## Deviations recorded

1. **Coexisting user-scope upstream copy (`i-have-adhd`)**: Both Codex (`139` entries) and ZCode (`153` entries) reported upstream `i-have-adhd` in user scope alongside project-scoped `super-i-have-adhd`. Explicit `/super-i-have-adhd` invocation was used so routing hit the canonical Hub package (verified by `阿舟 · i-have-adhd` and `super-i-have-adhd.receipt.v1` anchors on ZCode); bare `/i-have-adhd` collision behavior was not tested here.
- All runs verified `git_invariant: true`. `~/.claude/settings.json` (`80d00576...`) and `~/.zcode/cli/config.json` (`22f8fa64...`) matched their pre-run SHA-256 baselines across both batches; `~/.codex/config.toml` matched its `bbeefa8c` pre-run SHA-256 (`77b88c7c...`) across the `bbeefa8c` batch.
- Config baseline note: Between the earlier `d67dacb8` run window and the `bbeefa8c` run window, `~/.codex/config.toml` was modified externally on disk (`9aeb11ca...` → `77b88c7c...` while no Codex run executed in this workflow). Throughout the complete `bbeefa8c` batch, all three global host configuration files kept identical pre/post SHA-256 digests.


## Reproduction

1. Run `prepare` and `discover` for `super-i-have-adhd`, inspecting raw entries for any user-scope `i-have-adhd` shadow.
2. Run inputs `a` and `b` naming `super-i-have-adhd` explicitly.

## Claim boundary

This proves all three maintained hosts discover `super-i-have-adhd` (`bbeefa8c`) alongside user-scope `i-have-adhd`, ZCode executes the full start contract (first-line next action, 3 numbered steps, `合同接管`, `状态重述`, `super-i-have-adhd.receipt.v1`) and exit phrase, and Claude Code executes the `stop adhd mode` exit cleanly. Claude start (`HOLD` timeout) and Codex invocation (`HOLD` usage limit) remain unverified.
