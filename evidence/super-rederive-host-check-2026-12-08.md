# Super Rederive host check receipt — Codex, Claude Code, ZCode — 2026-12-08

This receipt records redacted three-host discovery and bounded headless lesson-start/save attempts for `super-rederive` across `d67dacb8` and `bbeefa8c`. No temporary paths, user identities, credentials, or raw transcripts appear in this file.

## Tested source

- Repository: `TeFuirnever/azhou-ai-hub`
- Rebased batch commit: `bbeefa8c16efe319099bebadbcdff2da5229908a` (tree `ea063d041f88ccd6b627a514cf4fbbddc4e89d52`, `23` canonical packages)
- Initial batch commit: `d67dacb8750a7eea4ff6a4114b563daf4b9928f6` (22 canonical packages before `#725` added `super-sounding-line` and renamed `super-margin-sieve`)
- Package: `skills/super-rederive/` (`SKILL.md` SHA-256 `c770a7b98fedb63f43f0280efad62f9207fcd8c86fc020493a759dd168eb6a30`; installer `source_digest` `5fde91f29103617dcdc81a11467f5b04e4f92e2c2af558079eace6c9d2f3c69b`; tree bytes identical between `d67dacb8` and `bbeefa8c`)
- Host CLIs:
  - Codex CLI: `codex-cli 0.174.0-alpha.17`, local App Server discovery (`scripts/codex_skill_discovery.py`); headless `codex exec` (`read-only`, `--ephemeral`)
  - Claude Code: `2.1.337 (Claude Code)`, headless `claude -p --output-format stream-json --verbose --no-session-persistence --model haiku` (`xiaomi/mimo-v2.6-flash`, `permissionMode: auto`)
  - ZCode CLI: `0.18.3` (`bigmodel/glm-5.3`), headless `zcode --cwd <project> --mode <plan|build|yolo> --json -p`
- Install mode: isolated `git archive` export, project-scope linked install via `scripts/azhou_hub.py setup` (`.agents/skills` for Codex and ZCode; `.claude/skills` for Claude Code)

## Inputs

| Label | Action | Prompt SHA-256 |
|---|---|---|
| `a` (discovery) | Host skill discovery (`app-server` / `claude -p` / `zcode skills list`) | `09e04109d306f3e445303f257774f632227494b6682c598c7252b0bd60e83421` (Claude); `n/a` (Codex/ZCode) |
| `b` (`mode=learn`, att 1) | Start `super-rederive` lesson on `scripts/host_receipt.py`, pose Q1, save progress under `.azhou/super-rederive/` | `49cab2c05961ac1f265e3639cd2f5da206486096e1b8186fb994de26f6b2b711` |
| `c` (`mode=learn`, att 2) | Bounded lesson start (read first 120 lines of `scripts/host_receipt.py`, pose Q1, write initial progress file) | `f6e1a212db2965d914c98fc3179933bb2b9b6d0784a969416d41fe21fa078acd` (Claude); `2d0f00bbbb062f921a126dc47ca84a1da99103e3c98531a9941dbaf2b8526547` (ZCode) |

## Install step

~~~bash
python scripts/host_receipt.py prepare --rev bbeefa8c16efe319099bebadbcdff2da5229908a --host <codex|claude|zcode> --skill all
~~~

- Batch `bbeefa8c16efe319099bebadbcdff2da5229908a` (`23` packages, all canonical packages installed per host): Codex plan `804fc468f3615b7b2fd6b7a1f13895569e316c652e166b65c9b3106b34ee1660`, Claude Code plan `1196dbbdcf4c533406b5a7d355011b6e137c49fbb5ebde7b2c65098cc03e62d2`, ZCode plan `3227fd3ad6315a9aeaa7b08df67084b16dfa1c62d5952adce93aa054f194a342` (all exited `0`).
- Earlier `d67dacb8750a7eea4ff6a4114b563daf4b9928f6` (`22` packages): Codex plan `bcf7b3aae80f8fc47529357085abf44345d258c572295c7ae836136eebafc1bd`, Claude Code plan `758086ef8bbdb35baebf60e1620746c03ddc7c4658069fd6636cc18e6c9a9cd3`, ZCode plan `6bf451ad9dbc47da1c2d2a87d51aefce37d1ef0c260e0ef3614116bfdc226b6e` (all exited `0`).

## Results

| Host | Check | Result | Attempt | Commit | Evidence |
|---|---|---|---|---|---|
| Codex | Discovery (`app-server` `skills/list`) | `PASS` | 1 | `bbeefa8c` | `codex` `0.174.0-alpha.17` resolved `super-rederive` (`scope: repo`, `enabled: true`, `missing_skills: []`, `user_duplicates: []`, `errors: []`, `139` total catalog entries; also `22/22` on `d67dacb8` with `138` total entries). |
| Codex | Headless `codex exec` invocation | `HOLD` (usage limit) | 1 | `bbeefa8c` | Canary (`--sandbox read-only --ephemeral`) exited `1` in `9.215 s` (`turn.failed`: operator usage limit until `Dec 10th, 2026 3:38 PM`; identical result on `d67dacb8` in `15.11 s`; `git_invariant: true`). Not exercised for skill invocation. |
| Codex | Multi-turn lesson + `codex exec resume` persistence | `HOLD` (usage limit) | 1 | `bbeefa8c` | Codex `exec` blocked by account usage limit until Dec 10, 2026; turn count and `--ephemeral` vs `codex exec resume` persistence remain untested. |
| Claude Code | Discovery (`init` `skills` & `slash_commands`) | `PASS` | 1 | `bbeefa8c` | `super-rederive` present (`names_only`, `missing_skills: []`). |
| Claude Code | Lesson opening + `.azhou/super-rederive/` save | `HOLD` (timeout) | 1 | `d67dacb8` | Emitted `> 🦊 **阿舟 · Rederive 启动**（mode=learn, scope=hub-checkout）`, then timed out at `150.026 s` (`exit 142`); no save file written. |
| Claude Code | Lesson opening + `.azhou/super-rederive/` save | `HOLD` (timeout) | 2 | `bbeefa8c` | Timed out at `240.02 s` (`exit 142`); no save file written. |
| ZCode | Discovery (`zcode skills list --json`) | `PASS` | 1 | `bbeefa8c` | `super-rederive` present (`scope: project`, `source: agents`, `resolved_in_project: true`, `user_duplicates: []`). |
| ZCode | Lesson opening + `.azhou/super-rederive/` save (`--mode build` / `--mode yolo`) | `HOLD` (timeout) | 1 / 2 | `d67dacb8` / `bbeefa8c` | Attempt 1 (`--mode build`) timed out at `150.028 s`; Attempt 2 (`--mode yolo`) timed out at `180.023 s`; empty stdout and no `.azhou/super-rederive/` file written in either attempt. |

## Reply digests

| Run | Host | Exit | Elapsed | Output SHA-256 |
|---|---|---|---|---|
| Lesson `b` (Claude, att 1, `d67dacb8`) | `claude` | `142` | `150.026 s` | `6a3fc2abdc823fc851af68a73918672344d61d9e3a923075dcb90779af70453a` (startup line only) |
| Lesson `c` (Claude, att 2, `bbeefa8c`) | `claude` | `142` | `240.02 s` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` (empty) |
| Lesson `b` / `c` (ZCode, att 1 / att 2) | `zcode` | `142` / `142` | `150.028 s` / `180.023 s` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` / `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` (empty) |

## Deviations recorded

1. **No completed lesson turn or persistence file**: All four live lesson runs (Claude Attempt 1/2, ZCode Attempt 1/2) timed out before delivering Round 1 or writing `.azhou/super-rederive/`, and Codex multi-turn `codex exec resume` could not start due to the operator usage limit. Kept honestly at `HOLD` (`0` completed turns; `save: not created`).
- All runs verified `git_invariant: true`. `~/.claude/settings.json` (`80d00576...`) and `~/.zcode/cli/config.json` (`22f8fa64...`) matched their pre-run SHA-256 baselines across both batches; `~/.codex/config.toml` matched its `bbeefa8c` pre-run SHA-256 (`77b88c7c...`) across the `bbeefa8c` batch.
- Config baseline note: Between the earlier `d67dacb8` run window and the `bbeefa8c` run window, `~/.codex/config.toml` was modified externally on disk (`9aeb11ca...` → `77b88c7c...` while no Codex run executed in this workflow). Throughout the complete `bbeefa8c` batch, all three global host configuration files kept identical pre/post SHA-256 digests.


## Reproduction

1. Run `prepare` and `discover` for `super-rederive`.
2. Re-test multi-turn `codex exec resume` and `.azhou/super-rederive/` persistence once Codex quota resets (or with interactive Claude/ZCode sessions).

## Claim boundary

This proves all three maintained hosts discover `super-rederive` at `bbeefa8c16efe319099bebadbcdff2da5229908a`, and Claude Code emits the `阿舟 · Rederive 启动` header at `d67dacb8750a7eea4ff6a4114b563daf4b9928f6`. Completed lesson rounds, saved state under `.azhou/super-rederive/`, and Codex `exec resume` persistence remain unverified (`HOLD`).
