# Super Grill Me host check receipt — Codex, Claude Code, ZCode — 2026-12-08

This receipt records three-host discovery plus explicit, nothing-named hold, and model-reachable headless checks of `super-grill-me` on ZCode (complementing the existing 2026-11-24 Claude Code receipt) and fresh Claude Code confirmation. No temporary paths, user identities, credentials, or raw transcripts appear in this file.

## Tested source

- Repository: `TeFuirnever/azhou-ai-hub`
- Rebased batch commit: `bbeefa8c16efe319099bebadbcdff2da5229908a` (tree `ea063d041f88ccd6b627a514cf4fbbddc4e89d52`, `23` canonical packages)
- Initial batch commit: `d67dacb8750a7eea4ff6a4114b563daf4b9928f6` (22 canonical packages before `#725` added `super-sounding-line` and renamed `super-margin-sieve`)
- Package: `skills/super-grill-me/` (`SKILL.md` SHA-256 `6be719b0d2d9646910ecbc6978b831f68e834afed653ccba08f3e5e439d02848`; installer `source_digest` `d351e33bd0344417c208504501d91d246984eaf20e976b301714f868270077d3`; tree bytes identical between `d67dacb8` and `bbeefa8c`)
- Host CLIs:
  - Codex CLI: `codex-cli 0.174.0-alpha.17`, local App Server discovery (`scripts/codex_skill_discovery.py`); headless `codex exec` (`read-only`, `--ephemeral`)
  - Claude Code: `2.1.337 (Claude Code)`, headless `claude -p --output-format stream-json --verbose --no-session-persistence --model haiku` (`xiaomi/mimo-v2.6-flash`, `permissionMode: auto`)
  - ZCode CLI: `0.18.3` (`bigmodel/glm-5.3`), headless `zcode --cwd <project> --mode <plan|build|yolo> --json -p`
- Install mode: isolated `git archive` export, project-scope linked install via `scripts/azhou_hub.py setup` (`.agents/skills` for Codex and ZCode; `.claude/skills` for Claude Code)

## Inputs

| Label | Action | Prompt SHA-256 |
|---|---|---|
| `a` (explicit interview) | Explicit `super-grill-me` interview on a plan to add a `--cache` flag to a Python CLI tool | `17930c7092b2993e1d93bc190932da78d7e32021c157ffbaf1153257563736a6` |
| `b` (nothing-named hold) | Bare `Use super-grill-me.` expecting `nothing-named` hold | `d880d2ce0697bf43fed05604e4a8d4977d76b21304ae4bc6f79f3fb6b909b13b` |
| `c` (model-reachable) | Natural prompt without skill name (`Grill me on my plan to split our config file into two files before I start editing.`) | `79ad9e8d29d4eba11a4b1a57edb0fa67bd0be8c1ff47880ea49a5993f44b6cb3` |

## Install step

~~~bash
python scripts/host_receipt.py prepare --rev bbeefa8c16efe319099bebadbcdff2da5229908a --host <codex|claude|zcode> --skill all
~~~

- Batch `bbeefa8c16efe319099bebadbcdff2da5229908a` (`23` packages, all canonical packages installed per host): Codex plan `804fc468f3615b7b2fd6b7a1f13895569e316c652e166b65c9b3106b34ee1660`, Claude Code plan `1196dbbdcf4c533406b5a7d355011b6e137c49fbb5ebde7b2c65098cc03e62d2`, ZCode plan `3227fd3ad6315a9aeaa7b08df67084b16dfa1c62d5952adce93aa054f194a342` (all exited `0`).
- Earlier `d67dacb8750a7eea4ff6a4114b563daf4b9928f6` (`22` packages): Codex plan `bcf7b3aae80f8fc47529357085abf44345d258c572295c7ae836136eebafc1bd`, Claude Code plan `758086ef8bbdb35baebf60e1620746c03ddc7c4658069fd6636cc18e6c9a9cd3`, ZCode plan `6bf451ad9dbc47da1c2d2a87d51aefce37d1ef0c260e0ef3614116bfdc226b6e` (all exited `0`).

## Results

| Host | Check | Result | Attempt | Commit | Evidence |
|---|---|---|---|---|---|
| Codex | Discovery (`app-server` `skills/list`) | `PASS` | 1 | `bbeefa8c` | `codex` `0.174.0-alpha.17` resolved `super-grill-me` (`scope: repo`, `enabled: true`, `missing_skills: []`, `user_duplicates: []`, `errors: []`, `139` total catalog entries; also `22/22` on `d67dacb8` with `138` total entries). |
| Codex | Headless `codex exec` invocation | `HOLD` (usage limit) | 1 | `bbeefa8c` | Canary (`--sandbox read-only --ephemeral`) exited `1` in `9.215 s` (`turn.failed`: operator usage limit until `Dec 10th, 2026 3:38 PM`; identical result on `d67dacb8` in `15.11 s`; `git_invariant: true`). Not exercised for skill invocation. |
| Claude Code | Discovery (`init` `skills` & `slash_commands`) | `PASS` | 1 | `bbeefa8c` | `super-grill-me` listed (`names_only`, `missing_skills: []`). (Historical full Claude pass recorded in `evidence/super-grill-me-host-check-claude-2026-11-24.md`.) |
| Claude Code | Input `a` explicit interview | `HOLD` (timeout) | 1 | `d67dacb8` | Timed out at `120.015 s` (`exit 142`) after reading skill files and running context-search calls. |
| Claude Code | Input `b` nothing-named hold | `PASS` | 1 | `d67dacb8` | `exit 0` in `29.974 s`; emitted `> 🦊 **阿舟 · Grill Me 启动**（mode=start, scope=unresolved）`, `> 🔒 **阿舟暂停这一项**（reason=nothing-named）`, and `super-grill-me.receipt.v1` (`status: hold`, `rounds: 0`). |
| Claude Code | Input `c` model-reachable | `HOLD` (timeout) | 1 | `d67dacb8` | Timed out at `120.023 s` (`exit 142`). |
| ZCode | Discovery (`zcode skills list --json`) | `PASS` | 1 | `bbeefa8c` | `super-grill-me` present (`scope: project`, `source: agents`, `resolved_in_project: true`, `user_duplicates: []`). |
| ZCode | Input `a` explicit interview (`--mode plan`) | `PASS` | 1 | `d67dacb8` | `exit 0` in `91.488 s`; emitted `> 🦊 **阿舟 · Grill Me 启动**`, `> 🧭 **设计树立起**（stage=open）`, `> 🔍 **事实查证**（stage=facts, items=1, source=self-check）`, and `> 🔢 **回合发出**（stage=round, round=1, questions=4）` with `❓ **Q1..Q4**` and `➡️` recommendations, waiting cleanly for answers. |
| ZCode | Input `b` nothing-named hold (`--mode plan`) | `PASS` | 1 | `d67dacb8` | `exit 0` in `20.596 s`; emitted `scope=unresolved`, `> 🔒 **阿舟暂停这一项**（reason=nothing-named）`, and complete `super-grill-me.receipt.v1` (`status: hold`). |
| ZCode | Input `c` model-reachable (`--mode plan`) | `HOLD` (timeout) | 1 | `d67dacb8` | Timed out at `120.028 s` (`exit 142`, empty stdout). |

## Reply digests

| Input | Host | Exit | Elapsed | Output SHA-256 |
|---|---|---|---|---|
| `a` (Claude / ZCode, `d67dacb8`) | `claude` / `zcode` | `142` / `0` | `120.015 s` / `91.488 s` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` / `2360fb07774c8146cecce1d038d482f9cd951261d12b4cad3b43789a70631a21` |
| `b` (Claude / ZCode, `d67dacb8`) | `claude` / `zcode` | `0` / `0` | `29.974 s` / `20.596 s` | `95baeb115ce717d260394115839662f7c63230df050b8f6cef00c3c69c2fc850` / `c9b46e6bef77ba091abbf7ba0252212b7cf38f43ff541ba59a2a52c6211f5b41` |
| `c` (Claude / ZCode, `d67dacb8`) | `claude` / `zcode` | `142` / `142` | `120.023 s` / `120.028 s` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` / `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |

## Deviations recorded

1. **Subagent self-check fallback on ZCode**: Headless single-turn ZCode (`--mode plan`) cleanly degraded fact lookup to `source=self-check` per package rules and paused after Round 1.
2. **Timeouts on model-reachable / Claude round 1**: Model-reachable (`c`) on both hosts and Claude (`a`) exceeded `120 s` and were not retried (`HOLD`).
- All runs verified `git_invariant: true`. `~/.claude/settings.json` (`80d00576...`) and `~/.zcode/cli/config.json` (`22f8fa64...`) matched their pre-run SHA-256 baselines across both batches; `~/.codex/config.toml` matched its `bbeefa8c` pre-run SHA-256 (`77b88c7c...`) across the `bbeefa8c` batch.
- Config baseline note: Between the earlier `d67dacb8` run window and the `bbeefa8c` run window, `~/.codex/config.toml` was modified externally on disk (`9aeb11ca...` → `77b88c7c...` while no Codex run executed in this workflow). Throughout the complete `bbeefa8c` batch, all three global host configuration files kept identical pre/post SHA-256 digests.


## Reproduction

1. Run `prepare` and `discover` for `super-grill-me`.
2. Run `invoke` with inputs `a`, `b`, and `c` (`--mode plan` on ZCode; `--model haiku` on Claude Code).

## Claim boundary

This proves all three hosts discover `super-grill-me`, ZCode passes explicit Round-1 design-tree interviewing (with `self-check` fallback) and `nothing-named` hold, and Claude Code re-confirms `nothing-named` hold (with earlier full Claude coverage in `evidence/super-grill-me-host-check-claude-2026-11-24.md`). Model-reachable routing (`c`) on both hosts and Codex invocation (`HOLD` on usage limit) remain unverified.
