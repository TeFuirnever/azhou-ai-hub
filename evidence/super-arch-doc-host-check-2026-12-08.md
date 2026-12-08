# Super Arch Doc host check receipt — Codex, Claude Code, ZCode — 2026-12-08

This receipt records three-host discovery, `new_doc.py` scaffolding attempts, and independent `verify_doc.py` checks for `super-arch-doc` across `d67dacb8` and `bbeefa8c` (PlantUML CLI render gate `not-run`). No temporary paths, user identities, credentials, or raw transcripts appear in this file.

## Tested source

- Repository: `TeFuirnever/azhou-ai-hub`
- Rebased batch commit: `bbeefa8c16efe319099bebadbcdff2da5229908a` (tree `ea063d041f88ccd6b627a514cf4fbbddc4e89d52`, `23` canonical packages)
- Initial batch commit: `d67dacb8750a7eea4ff6a4114b563daf4b9928f6` (22 canonical packages before `#725` added `super-sounding-line` and renamed `super-margin-sieve`)
- Package: `skills/super-arch-doc/` (`SKILL.md` SHA-256 `4e69ba551873f5bd8899c23a9ff1203623aa5ad37b6df78c2bb1ba956de99ac5`; installer `source_digest` `2d1272c36f95bf5b0bd4b4d1adae6fe8f6f9e6d4bf76718b639695f58ae931dd`; tree bytes identical between `d67dacb8` and `bbeefa8c`)
- Host CLIs:
  - Codex CLI: `codex-cli 0.174.0-alpha.17`, local App Server discovery (`scripts/codex_skill_discovery.py`); headless `codex exec` (`read-only`, `--ephemeral`)
  - Claude Code: `2.1.337 (Claude Code)`, headless `claude -p --output-format stream-json --verbose --no-session-persistence --model haiku` (`xiaomi/mimo-v2.6-flash`, `permissionMode: auto`)
  - ZCode CLI: `0.18.3` (`bigmodel/glm-5.3`), headless `zcode --cwd <project> --mode <plan|build|yolo> --json -p`
- Install mode: isolated `git archive` export, project-scope linked install via `scripts/azhou_hub.py setup` (`.agents/skills` for Codex and ZCode; `.claude/skills` for Claude Code)

## Inputs

| Label | Action | Prompt SHA-256 |
|---|---|---|
| `a` (scaffold + verify, att 1) | Scaffold minimal ARCH doc with `new_doc.py` into `./arch-sample/minimal-arch.md` and run `verify_doc.py` | `64b6265b7d629f8e4c8e2c54bbf9093f1b0636dbd3e2b04bbc00a55a1bce2691` (Claude); `891afc0b0007d35000f3b44141a21c4c614ef293709a4af314c423d2ce68ec5a` (ZCode) |
| `b` (scaffold + verify, att 2) | Same bounded `new_doc.py` + `verify_doc.py` on `bbeefa8c16efe319099bebadbcdff2da5229908a` | `bb069f0b9a6d4567b5308866a1770b0bc77d690b411ab2d310d75f961844baa5` (Claude); `ac369fb6a7f73d4cd13d6b32e8e86e3ee3ee62ff06985203dc2d74fbfd29c73e` (ZCode) |

## Install step

~~~bash
python scripts/host_receipt.py prepare --rev bbeefa8c16efe319099bebadbcdff2da5229908a --host <codex|claude|zcode> --skill all
~~~

- Batch `bbeefa8c16efe319099bebadbcdff2da5229908a` (`23` packages, all canonical packages installed per host): Codex plan `804fc468f3615b7b2fd6b7a1f13895569e316c652e166b65c9b3106b34ee1660`, Claude Code plan `1196dbbdcf4c533406b5a7d355011b6e137c49fbb5ebde7b2c65098cc03e62d2`, ZCode plan `3227fd3ad6315a9aeaa7b08df67084b16dfa1c62d5952adce93aa054f194a342` (all exited `0`).
- Earlier `d67dacb8750a7eea4ff6a4114b563daf4b9928f6` (`22` packages): Codex plan `bcf7b3aae80f8fc47529357085abf44345d258c572295c7ae836136eebafc1bd`, Claude Code plan `758086ef8bbdb35baebf60e1620746c03ddc7c4658069fd6636cc18e6c9a9cd3`, ZCode plan `6bf451ad9dbc47da1c2d2a87d51aefce37d1ef0c260e0ef3614116bfdc226b6e` (all exited `0`).

## Results

| Host | Check | Result | Attempt | Commit | Evidence |
|---|---|---|---|---|---|
| Codex | Discovery (`app-server` `skills/list`) | `PASS` | 1 | `bbeefa8c` | `codex` `0.174.0-alpha.17` resolved `super-arch-doc` (`scope: repo`, `enabled: true`, `missing_skills: []`, `user_duplicates: []`, `errors: []`, `139` total catalog entries; also `22/22` on `d67dacb8` with `138` total entries). |
| Codex | Headless `codex exec` invocation | `HOLD` (usage limit) | 1 | `bbeefa8c` | Canary (`--sandbox read-only --ephemeral`) exited `1` in `9.215 s` (`turn.failed`: operator usage limit until `Dec 10th, 2026 3:38 PM`; identical result on `d67dacb8` in `15.11 s`; `git_invariant: true`). Not exercised for skill invocation. |
| Codex | `new_doc.py` + `verify_doc.py` | `HOLD` (usage limit) | 1 | `bbeefa8c` | Not exercised due to Codex usage limit until Dec 10, 2026. |
| Claude Code | Discovery (`init` `skills` & `slash_commands`) | `PASS` | 1 | `bbeefa8c` | `super-arch-doc` listed (`names_only`, `missing_skills: []`). |
| Claude Code | `new_doc.py` + `verify_doc.py` + independent `verify_doc.py` | `HOLD` (timeout, verified scaffold written) | 1 | `d67dacb8` | Emitted `> 🦊 **阿舟 · Arch Doc 启动**（mode=draft, scope=./arch-sample/minimal-arch.md）`, ran `new_doc.py` writing `arch-sample/minimal-arch.md` (`26,464` B, SHA-256 `573cd16fcb896743`), ran `verify_doc.py`, then timed out at `180.027 s` (`exit 142`) editing control tables. Independent `verify_doc.py` on `arch-sample/minimal-arch.md` exited `0` (`✅ 验证通过 — 配平/链接/图注入账/changelog 有序/空白 全部通过`). |
| Claude Code | `new_doc.py` + `verify_doc.py` | `HOLD` (timeout) | 2 | `bbeefa8c` | Timed out at `240.024 s` (`exit 142`); no file written. |
| ZCode | Discovery (`zcode skills list --json`) | `PASS` | 1 | `bbeefa8c` | `super-arch-doc` resolved (`scope: project`, `source: agents`, `resolved_in_project: true`, `user_duplicates: []`). |
| ZCode | `new_doc.py` + `verify_doc.py` (`--mode build`) | `HOLD` (timeout) | 1 | `d67dacb8` | Timed out at `180.032 s` (`exit 142`); no file written. |
| ZCode | `new_doc.py` + `verify_doc.py` (`--mode yolo`) + independent `verify_doc.py` | `HOLD` (timeout, verified scaffold written) | 2 | `bbeefa8c` | Executed `new_doc.py` writing `arch-sample/minimal-arch.md` (`26,454` B, SHA-256 `03fe79eaeb171ecaa86cb7ee5075d5f75d5fc5f0ab3c5c2b151cc80bbba3c454`), then timed out at `180.029 s` (`exit 142`). Independent `verify_doc.py` exited `0` (`✅ 验证通过 — 配平/链接/图注入账/changelog 有序/空白 全部通过`). |

## Reply digests

| Run | Host | Exit | Elapsed | Output SHA-256 |
|---|---|---|---|---|
| `a` (Claude, att 1 `d67dacb8` / ZCode att 1 `d67dacb8`) | `claude` / `zcode` | `142` / `142` | `180.027 s` / `180.032 s` | `e1a485710e9b14a822562afc63e7fb84a3a697d602c44e1160c4b4fca4d65034` / `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `b` (Claude, att 2 `bbeefa8c` / ZCode att 2 `bbeefa8c`) | `claude` / `zcode` | `142` / `142` | `240.024 s` / `180.029 s` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` / `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` (empty) |

## Deviations recorded

1. **Timeouts before final receipt**: Both Claude Code (Attempt 1) and ZCode (`--mode yolo`, Attempt 2) scaffolded valid `arch-sample/minimal-arch.md` documents verified independently by `verify_doc.py` (`exit 0`), yet both timed out before completing the closing receipt reply (`HOLD`).
2. **Optional PlantUML CLI**: `--plantuml-cli` rendering remained `not-run`.
- All runs verified `git_invariant: true`. `~/.claude/settings.json` (`80d00576...`) and `~/.zcode/cli/config.json` (`22f8fa64...`) matched their pre-run SHA-256 baselines across both batches; `~/.codex/config.toml` matched its `bbeefa8c` pre-run SHA-256 (`77b88c7c...`) across the `bbeefa8c` batch.
- Config baseline note: Between the earlier `d67dacb8` run window and the `bbeefa8c` run window, `~/.codex/config.toml` was modified externally on disk (`9aeb11ca...` → `77b88c7c...` while no Codex run executed in this workflow). Throughout the complete `bbeefa8c` batch, all three global host configuration files kept identical pre/post SHA-256 digests.


## Reproduction

1. Run `prepare` and `discover` for `super-arch-doc`.
2. Scaffold with `new_doc.py software-implementation-architecture ARCH-2026-002 "Minimal Sample" --out ./arch-sample/minimal-arch.md` and validate with `verify_doc.py ./arch-sample/minimal-arch.md`.

## Claim boundary

This proves all three maintained hosts discover `super-arch-doc` (`bbeefa8c`), and both Claude Code and ZCode (`--mode yolo`) drive `new_doc.py` to produce `arch-sample/minimal-arch.md` passing independent `verify_doc.py` (`exit 0`). Completed full-turn receipts, optional PlantUML CLI checks (`not-run`), and Codex invocation (`HOLD`) remain unverified.
