# Super Excalidraw Diagram host check receipt — Codex, Claude Code, ZCode — 2026-12-08

This receipt records three-host discovery and bounded headless scene-generation + stdlib hygiene/handdrawn-style validation attempts for `super-excalidraw-diagram` across `d67dacb8` and `bbeefa8c` (offline npm/Playwright SVG/PNG render `not-run`). No temporary paths, user identities, credentials, or raw transcripts appear in this file.

## Tested source

- Repository: `TeFuirnever/azhou-ai-hub`
- Rebased batch commit: `bbeefa8c16efe319099bebadbcdff2da5229908a` (tree `ea063d041f88ccd6b627a514cf4fbbddc4e89d52`, `23` canonical packages)
- Initial batch commit: `d67dacb8750a7eea4ff6a4114b563daf4b9928f6` (22 canonical packages before `#725` added `super-sounding-line` and renamed `super-margin-sieve`)
- Package: `skills/super-excalidraw-diagram/` (`SKILL.md` SHA-256 `7ad6657ef1142267d8ab88ab6bb77eb7f54fbd55cf1a4ac586ae18243b9c71d5`; installer `source_digest` `d80eee148392f9beb6b37bc88a16f50e4774673da80a1b9d0eaf59590a03efa0`; tree bytes identical between `d67dacb8` and `bbeefa8c`)
- Host CLIs:
  - Codex CLI: `codex-cli 0.174.0-alpha.17`, local App Server discovery (`scripts/codex_skill_discovery.py`); headless `codex exec` (`read-only`, `--ephemeral`)
  - Claude Code: `2.1.337 (Claude Code)`, headless `claude -p --output-format stream-json --verbose --no-session-persistence --model haiku` (`xiaomi/mimo-v2.6-flash`, `permissionMode: auto`)
  - ZCode CLI: `0.18.3` (`bigmodel/glm-5.3`), headless `zcode --cwd <project> --mode <plan|build|yolo> --json -p`
- Install mode: isolated `git archive` export, project-scope linked install via `scripts/azhou_hub.py setup` (`.agents/skills` for Codex and ZCode; `.claude/skills` for Claude Code)

## Inputs

| Label | Action | Prompt SHA-256 |
|---|---|---|
| `a` (scene + stdlib checks, att 1) | Write minimal 3-box `./sample.excalidraw`, run `check-scene-hygiene.py` & `check-handdrawn-style.py`, mark render/PNG unrun | `42c27b753e3bd513f4ac9d80956b4df2d65b69512dd8fcb56b919c29beafbb5d` (Claude); `4ef0e8eba9498d1dc39b5fd046e149bc75a2d8ccef85414d7b3f20683fae9eda` (ZCode) |
| `b` (scene + stdlib checks, att 2) | Same bounded step with no-workflow/no-search instruction on `bbeefa8c16efe319099bebadbcdff2da5229908a` | `7baf55837c599117358f0543fe0622510a5b90fc2d450c46e657e0bbbd8f045e` (Claude); `049b74c126b5e33ca4a54c31a30b75ca5ec73a9e4612da6fe88dd720b38a68df` (ZCode) |

## Install step

~~~bash
python scripts/host_receipt.py prepare --rev bbeefa8c16efe319099bebadbcdff2da5229908a --host <codex|claude|zcode> --skill all
~~~

- Batch `bbeefa8c16efe319099bebadbcdff2da5229908a` (`23` packages, all canonical packages installed per host): Codex plan `804fc468f3615b7b2fd6b7a1f13895569e316c652e166b65c9b3106b34ee1660`, Claude Code plan `1196dbbdcf4c533406b5a7d355011b6e137c49fbb5ebde7b2c65098cc03e62d2`, ZCode plan `3227fd3ad6315a9aeaa7b08df67084b16dfa1c62d5952adce93aa054f194a342` (all exited `0`).
- Earlier `d67dacb8750a7eea4ff6a4114b563daf4b9928f6` (`22` packages): Codex plan `bcf7b3aae80f8fc47529357085abf44345d258c572295c7ae836136eebafc1bd`, Claude Code plan `758086ef8bbdb35baebf60e1620746c03ddc7c4658069fd6636cc18e6c9a9cd3`, ZCode plan `6bf451ad9dbc47da1c2d2a87d51aefce37d1ef0c260e0ef3614116bfdc226b6e` (all exited `0`).

## Results

| Host | Check | Result | Attempt | Commit | Evidence |
|---|---|---|---|---|---|
| Codex | Discovery (`app-server` `skills/list`) | `PASS` | 1 | `bbeefa8c` | `codex` `0.174.0-alpha.17` resolved `super-excalidraw-diagram` (`scope: repo`, `enabled: true`, `missing_skills: []`, `user_duplicates: []`, `errors: []`, `139` total catalog entries; also `22/22` on `d67dacb8` with `138` total entries). |
| Codex | Headless `codex exec` invocation | `HOLD` (usage limit) | 1 | `bbeefa8c` | Canary (`--sandbox read-only --ephemeral`) exited `1` in `9.215 s` (`turn.failed`: operator usage limit until `Dec 10th, 2026 3:38 PM`; identical result on `d67dacb8` in `15.11 s`; `git_invariant: true`). Not exercised for skill invocation. |
| Codex | Local `.excalidraw` + stdlib checks / offline render | `HOLD` (usage limit) / `not-run` | 1 | `bbeefa8c` | Blocked by Codex usage limit until Dec 10, 2026. |
| Claude Code | Discovery (`init` `skills` & `slash_commands`) | `PASS` | 1 | `bbeefa8c` | `super-excalidraw-diagram` listed (`names_only`, `missing_skills: []`). |
| Claude Code | Local `.excalidraw` + stdlib checks | `HOLD` (timeout) | 1 | `d67dacb8` | Emitted `> 🦊 **阿舟 · Excalidraw Diagram 启动**（mode=create, deliverable=excalidraw, scope=3-box minimal scene）` and read reference docs before timing out at `180.027 s` (`exit 142`); `./sample.excalidraw` not written. |
| Claude Code | Local `.excalidraw` + stdlib checks | `HOLD` (timeout) | 2 | `bbeefa8c` | Timed out at `240.025 s` (`exit 142`); `./sample.excalidraw` not written. Offline npm/Playwright export `not-run`. |
| ZCode | Discovery (`zcode skills list --json`) | `PASS` | 1 | `bbeefa8c` | `super-excalidraw-diagram` resolved (`scope: project`, `source: agents`, `resolved_in_project: true`, `user_duplicates: []`). |
| ZCode | Local `.excalidraw` + stdlib checks (`--mode build` / `--mode yolo`) | `HOLD` (timeout) | 1 / 2 | `d67dacb8` / `bbeefa8c` | Attempt 1 (`180.032 s`) and Attempt 2 (`180.029 s`) timed out (`exit 142`) with empty stdout and no `./sample.excalidraw`; offline render `not-run`. |

## Reply digests

| Run | Host | Exit | Elapsed | Output SHA-256 |
|---|---|---|---|---|
| Input `a` (Claude / ZCode `d67dacb8`) | `claude` / `zcode` | `142` / `142` | `180.027 s` / `180.032 s` | `fb400889e5225aac517637544aabae895e5f678fdc2ea5044e5f169cec268639` / `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| Input `b` (Claude / ZCode `bbeefa8c`) | `claude` / `zcode` | `142` / `142` | `240.025 s` / `180.029 s` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` / `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` (empty) |

## Deviations recorded

1. **Timeouts before JSON emission; npm/Playwright `not-run`**: Neither host wrote `./sample.excalidraw` before timing out reading schema/style guides; npm dependency installation (`skills/super-excalidraw-diagram/scripts/package.json`) and Chromium visual export remained `not-run` throughout.
- All runs verified `git_invariant: true`. `~/.claude/settings.json` (`80d00576...`) and `~/.zcode/cli/config.json` (`22f8fa64...`) matched their pre-run SHA-256 baselines across both batches; `~/.codex/config.toml` matched its `bbeefa8c` pre-run SHA-256 (`77b88c7c...`) across the `bbeefa8c` batch.
- Config baseline note: Between the earlier `d67dacb8` run window and the `bbeefa8c` run window, `~/.codex/config.toml` was modified externally on disk (`9aeb11ca...` → `77b88c7c...` while no Codex run executed in this workflow). Throughout the complete `bbeefa8c` batch, all three global host configuration files kept identical pre/post SHA-256 digests.


## Reproduction

1. Run `prepare` and `discover` for `super-excalidraw-diagram`.
2. Re-test local JSON generation and stdlib checks (`check-scene-hygiene.py`, `check-handdrawn-style.py`) with a `>= 360 s` budget (and separate post-install testing if verifying Playwright SVG/PNG rendering).

## Claim boundary

This proves all three maintained hosts discover `super-excalidraw-diagram` (`bbeefa8c`), and Claude Code starts the skill (`阿舟 · Excalidraw Diagram 启动`) at `d67dacb8750a7eea4ff6a4114b563daf4b9928f6`. Headless scene creation, stdlib hygiene/handdrawn checks, offline render (`not-run`), and Codex invocation (`HOLD`) remain unverified.
