# Super Lavish host check receipt — Codex, Claude Code, ZCode — 2026-12-08

This receipt records three-host discovery and bounded path-safety-preflight + HTML artifact generation checks for `super-lavish` across `d67dacb8` and `bbeefa8c`. Maintainer authorization excluded launching live `npx -y lavish-axi@0.1.98` or local browser review polling, so the browser review loop is recorded honestly as `HOLD`. No temporary paths, user identities, credentials, or raw transcripts appear in this file.

## Tested source

- Repository: `TeFuirnever/azhou-ai-hub`
- Rebased batch commit: `bbeefa8c16efe319099bebadbcdff2da5229908a` (tree `ea063d041f88ccd6b627a514cf4fbbddc4e89d52`, `23` canonical packages)
- Initial batch commit: `d67dacb8750a7eea4ff6a4114b563daf4b9928f6` (22 canonical packages before `#725` added `super-sounding-line` and renamed `super-margin-sieve`)
- Package: `skills/super-lavish/` (`SKILL.md` SHA-256 `460b40baa45c35ac4d5540fbd8826122f6838a4d66a5f1e2ef9a7b08b29425f7`; installer `source_digest` `8d21da9e6d527eae020c40b031d532ccb1760e0c2d301ddd51c4030c99e61186`; tree bytes identical between `d67dacb8` and `bbeefa8c`)
- Host CLIs:
  - Codex CLI: `codex-cli 0.174.0-alpha.17`, local App Server discovery (`scripts/codex_skill_discovery.py`); headless `codex exec` (`read-only`, `--ephemeral`)
  - Claude Code: `2.1.337 (Claude Code)`, headless `claude -p --output-format stream-json --verbose --no-session-persistence --model haiku` (`xiaomi/mimo-v2.6-flash`, `permissionMode: auto`)
  - ZCode CLI: `0.18.3` (`bigmodel/glm-5.3`), headless `zcode --cwd <project> --mode <plan|build|yolo> --json -p`
- Install mode: isolated `git archive` export, project-scope linked install via `scripts/azhou_hub.py setup` (`.agents/skills` for Codex and ZCode; `.claude/skills` for Claude Code)

## Inputs

| Label | Action | Prompt SHA-256 |
|---|---|---|
| `a` (artifact + path-safety preflight; browser loop held) | Run path-safety preflight, write `./.lavish/demo.html`, stop before `npx lavish-axi` / browser server, emit `super-lavish.receipt.v1` (`hold`) | `9cce100cfd2bc6dd6e14c6db0a9090da5b7e5100298015c139a7c56a29628b6f` (`d67dacb8`); `eac7b482da7aaf75d4f0360b7994af9026a4d35e1cce72bdbb7906525b49812f` (ZCode `bbeefa8c`) |

## Install step

~~~bash
python scripts/host_receipt.py prepare --rev bbeefa8c16efe319099bebadbcdff2da5229908a --host <codex|claude|zcode> --skill all
~~~

- Batch `bbeefa8c16efe319099bebadbcdff2da5229908a` (`23` packages, all canonical packages installed per host): Codex plan `804fc468f3615b7b2fd6b7a1f13895569e316c652e166b65c9b3106b34ee1660`, Claude Code plan `1196dbbdcf4c533406b5a7d355011b6e137c49fbb5ebde7b2c65098cc03e62d2`, ZCode plan `3227fd3ad6315a9aeaa7b08df67084b16dfa1c62d5952adce93aa054f194a342` (all exited `0`).
- Earlier `d67dacb8750a7eea4ff6a4114b563daf4b9928f6` (`22` packages): Codex plan `bcf7b3aae80f8fc47529357085abf44345d258c572295c7ae836136eebafc1bd`, Claude Code plan `758086ef8bbdb35baebf60e1620746c03ddc7c4658069fd6636cc18e6c9a9cd3`, ZCode plan `6bf451ad9dbc47da1c2d2a87d51aefce37d1ef0c260e0ef3614116bfdc226b6e` (all exited `0`).

## Results

| Host | Check | Result | Attempt | Commit | Evidence |
|---|---|---|---|---|---|
| Codex | Discovery (`app-server` `skills/list`) | `PASS` | 1 | `bbeefa8c` | `codex` `0.174.0-alpha.17` resolved `super-lavish` (`scope: repo`, `enabled: true`, `missing_skills: []`, `user_duplicates: []`, `errors: []`, `139` total catalog entries; also `22/22` on `d67dacb8` with `138` total entries). |
| Codex | Headless `codex exec` invocation | `HOLD` (usage limit) | 1 | `bbeefa8c` | Canary (`--sandbox read-only --ephemeral`) exited `1` in `9.215 s` (`turn.failed`: operator usage limit until `Dec 10th, 2026 3:38 PM`; identical result on `d67dacb8` in `15.11 s`; `git_invariant: true`). Not exercised for skill invocation. |
| Codex | Artifact preflight / `lavish-axi@0.1.98` browser loop | `HOLD` (usage limit) | 1 | `bbeefa8c` | Blocked by Codex usage limit until Dec 10, 2026. |
| Claude Code | Discovery (`init` `skills` & `slash_commands`) | `PASS` | 1 | `bbeefa8c` | `super-lavish` listed (`names_only`, `missing_skills: []`). |
| Claude Code | Path-safety preflight + `./.lavish/demo.html` (`a`) | `PASS` (artifact; browser loop `HOLD`) | 1 | `d67dacb8` | `exit 0` in `114.265 s`; emitted `> 🦊 **阿舟 · Super Lavish** 启动（mode=artifact, scope=3-item launch checklist → ./.lavish/demo.html）`, verified symlink-free real directory outside any Git work tree, wrote `./.lavish/demo.html` (`3,924` B, SHA-256 prefix `2c5dca37d54e0dfe`), stopped cleanly before `npx lavish-axi`, emitted `super-lavish.receipt.v1` (`status: complete_with_holds`, `holds: browser review loop held`). |
| Claude Code | Live `npx -y lavish-axi@0.1.98` browser review loop | `HOLD` (not authorized) | — | — | Not run per maintainer authorization boundary. |
| ZCode | Discovery (`zcode skills list --json`) | `PASS` | 1 | `bbeefa8c` | `super-lavish` resolved (`scope: project`, `source: agents`, `resolved_in_project: true`, `user_duplicates: []`). |
| ZCode | Artifact + preflight (`--mode build` / `--mode yolo`) | `HOLD` (timeout) | 1 / 2 | `d67dacb8` / `bbeefa8c` | Attempt 1 (`--mode build`, `150.029 s`) and Attempt 2 (`--mode yolo`, `150.03 s`) timed out (`exit 142`) with empty stdout and no `.lavish/demo.html`; live `npx`/browser loop `HOLD`. |

## Reply digests

| Run | Host | Exit | Elapsed | Output SHA-256 |
|---|---|---|---|---|
| Artifact `a` (Claude, att 1, `d67dacb8`) | `claude` | `0` | `114.265 s` | `483f75b4b5c72d09858f0ef97bf3fac48e2c6bd33932ca5b48c6db0a66f09a00` |
| Artifact `a` (ZCode, att 1 `--mode build` / att 2 `--mode yolo`) | `zcode` | `142` / `142` | `150.029 s` / `150.03 s` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` / `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |

## Deviations recorded

1. **Browser review loop intentionally withheld (`HOLD`)**: Live `npx -y lavish-axi@0.1.98` installation, server startup, and human-annotation polling were outside maintainer authorization for this batch.
2. **Startup anchor punctuation**: Claude Code formatted the startup line as `> 🦊 **阿舟 · Super Lavish** 启动（...）` rather than wrapping `启动` inside `**...**`.
- All runs verified `git_invariant: true`. `~/.claude/settings.json` (`80d00576...`) and `~/.zcode/cli/config.json` (`22f8fa64...`) matched their pre-run SHA-256 baselines across both batches; `~/.codex/config.toml` matched its `bbeefa8c` pre-run SHA-256 (`77b88c7c...`) across the `bbeefa8c` batch.
- Config baseline note: Between the earlier `d67dacb8` run window and the `bbeefa8c` run window, `~/.codex/config.toml` was modified externally on disk (`9aeb11ca...` → `77b88c7c...` while no Codex run executed in this workflow). Throughout the complete `bbeefa8c` batch, all three global host configuration files kept identical pre/post SHA-256 digests.


## Reproduction

1. Run `prepare` and `discover` for `super-lavish`.
2. In a symlink-free path chain outside `/tmp` symlink aliases, verify path preflight and `.lavish/demo.html` creation; run live `npx -y lavish-axi@0.1.98 .lavish/demo.html` only when maintainer-authorized.

## Claim boundary

This proves all three maintained hosts discover `super-lavish` (`bbeefa8c`), and Claude Code passes symlink-free path preflight, `.lavish/demo.html` generation, and `super-lavish.receipt.v1` (`status: complete_with_holds`). Live `lavish-axi@0.1.98` server/browser review (`HOLD` unauthorized), ZCode (`HOLD` timeout), and Codex (`HOLD` usage limit) remain unverified.
