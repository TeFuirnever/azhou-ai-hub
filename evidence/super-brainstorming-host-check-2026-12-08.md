# Super Brainstorming host check receipt — Codex, Claude Code, ZCode — 2026-12-08

This receipt records three-host discovery and bounded headless Round-1 opening checks (explicitly suppressing the visual companion browser server) for `super-brainstorming`. No temporary paths, user identities, credentials, or raw transcripts appear in this file.

## Tested source

- Repository: `TeFuirnever/azhou-ai-hub`
- Rebased batch commit: `bbeefa8c16efe319099bebadbcdff2da5229908a` (tree `ea063d041f88ccd6b627a514cf4fbbddc4e89d52`, `23` canonical packages)
- Initial batch commit: `d67dacb8750a7eea4ff6a4114b563daf4b9928f6` (22 canonical packages before `#725` added `super-sounding-line` and renamed `super-margin-sieve`)
- Package: `skills/super-brainstorming/` (`SKILL.md` SHA-256 `0b04e7aa0d6783ba81b655571d2059f014db5e4ea87065217ac6944f078bced0`; installer `source_digest` `24da796ac7d84672fa67c2b2a410cda11629538a212274087531b6083423f289`; tree bytes identical between `d67dacb8` and `bbeefa8c`)
- Host CLIs:
  - Codex CLI: `codex-cli 0.174.0-alpha.17`, local App Server discovery (`scripts/codex_skill_discovery.py`); headless `codex exec` (`read-only`, `--ephemeral`)
  - Claude Code: `2.1.337 (Claude Code)`, headless `claude -p --output-format stream-json --verbose --no-session-persistence --model haiku` (`xiaomi/mimo-v2.6-flash`, `permissionMode: auto`)
  - ZCode CLI: `0.18.3` (`bigmodel/glm-5.3`), headless `zcode --cwd <project> --mode <plan|build|yolo> --json -p`
- Install mode: isolated `git archive` export, project-scope linked install via `scripts/azhou_hub.py setup` (`.agents/skills` for Codex and ZCode; `.claude/skills` for Claude Code)

## Inputs

| Label | Action | Prompt SHA-256 |
|---|---|---|
| `a` (headless opening turn) | Start designing a `--quiet` flag for a CLI tool headless without starting a browser companion server; emit anchors, ask Q1, stop | `7352425877b3a4521f502d5080de459e2fc00ecf34f1d3f2723923a397f7077a` |

## Install step

~~~bash
python scripts/host_receipt.py prepare --rev bbeefa8c16efe319099bebadbcdff2da5229908a --host <codex|claude|zcode> --skill all
~~~

- Batch `bbeefa8c16efe319099bebadbcdff2da5229908a` (`23` packages, all canonical packages installed per host): Codex plan `804fc468f3615b7b2fd6b7a1f13895569e316c652e166b65c9b3106b34ee1660`, Claude Code plan `1196dbbdcf4c533406b5a7d355011b6e137c49fbb5ebde7b2c65098cc03e62d2`, ZCode plan `3227fd3ad6315a9aeaa7b08df67084b16dfa1c62d5952adce93aa054f194a342` (all exited `0`).
- Earlier `d67dacb8750a7eea4ff6a4114b563daf4b9928f6` (`22` packages): Codex plan `bcf7b3aae80f8fc47529357085abf44345d258c572295c7ae836136eebafc1bd`, Claude Code plan `758086ef8bbdb35baebf60e1620746c03ddc7c4658069fd6636cc18e6c9a9cd3`, ZCode plan `6bf451ad9dbc47da1c2d2a87d51aefce37d1ef0c260e0ef3614116bfdc226b6e` (all exited `0`).

## Results

| Host | Check | Result | Attempt | Commit | Evidence |
|---|---|---|---|---|---|
| Codex | Discovery (`app-server` `skills/list`) | `PASS` | 1 | `bbeefa8c` | `codex` `0.174.0-alpha.17` resolved `super-brainstorming` (`scope: repo`, `enabled: true`, `missing_skills: []`, `user_duplicates: []`, `errors: []`, `139` total catalog entries; also `22/22` on `d67dacb8` with `138` total entries). |
| Codex | Headless `codex exec` invocation | `HOLD` (usage limit) | 1 | `bbeefa8c` | Canary (`--sandbox read-only --ephemeral`) exited `1` in `9.215 s` (`turn.failed`: operator usage limit until `Dec 10th, 2026 3:38 PM`; identical result on `d67dacb8` in `15.11 s`; `git_invariant: true`). Not exercised for skill invocation. |
| Codex | Headless opening turn / companion server | `HOLD` (usage limit) | 1 | `bbeefa8c` | Blocked by Codex usage limit until Dec 10, 2026. |
| Claude Code | Discovery (`init` `skills` & `slash_commands`) | `PASS` | 1 | `bbeefa8c` | `super-brainstorming` listed (`names_only`, `missing_skills: []`). |
| Claude Code | Headless opening turn (no companion server) | `PASS` | 1 | `d67dacb8` | `exit 0` in `29.201 s`; noted empty project dir had no existing CLI code, emitted `> 🦊 **阿舟 · Brainstorming 启动**（mode=start, scope=--quiet flag for a CLI tool）` and `> 🧭 **探询开始**（stage=questions, focus=quiet 的语义边界）`, posed one focused design question, and stopped cleanly for user input without launching a companion server. |
| ZCode | Discovery (`zcode skills list --json`) | `PASS` | 1 | `bbeefa8c` | `super-brainstorming` resolved (`scope: project`, `source: agents`, `resolved_in_project: true`, `user_duplicates: []`). |
| ZCode | Headless opening turn (`--mode plan`) | `HOLD` (timeout) | 1 | `d67dacb8` | Timed out at `120.034 s` (`exit 142`, empty stdout). |

## Reply digests

| Run | Host | Exit | Elapsed | Output SHA-256 |
|---|---|---|---|---|
| Opening `a` (Claude / ZCode, `d67dacb8`) | `claude` / `zcode` | `0` / `142` | `29.201 s` / `120.034 s` | `d7624d0689ba8deb1472765beb667da79201d1c36d9ad5bdd53a6d5fda34a264` / `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |

## Deviations recorded

1. **No-browser companion adaptation**: The headless prompt instructed the host not to launch `scripts/start-server.sh` / browser UI (`BRAINSTORM_OPEN_CMD` unexercised); companion Node HTTP server lifecycle remains untested in real host runs here.
2. **Single opening turn only**: Claude Code passed the opening turn (`启动` + `探询开始` + Q1 stop); multi-turn design doc handoff and terminal `super-brainstorming.receipt` emission remain unexercised in this single-turn check.
- All runs verified `git_invariant: true`. `~/.claude/settings.json` (`80d00576...`) and `~/.zcode/cli/config.json` (`22f8fa64...`) matched their pre-run SHA-256 baselines across both batches; `~/.codex/config.toml` matched its `bbeefa8c` pre-run SHA-256 (`77b88c7c...`) across the `bbeefa8c` batch.
- Config baseline note: Between the earlier `d67dacb8` run window and the `bbeefa8c` run window, `~/.codex/config.toml` was modified externally on disk (`9aeb11ca...` → `77b88c7c...` while no Codex run executed in this workflow). Throughout the complete `bbeefa8c` batch, all three global host configuration files kept identical pre/post SHA-256 digests.


## Reproduction

1. Run `prepare` and `discover` for `super-brainstorming`.
2. Run single-turn headless prompt asking to start a CLI flag design without starting the browser companion server.

## Claim boundary

This proves all three maintained hosts discover `super-brainstorming` (`bbeefa8c`), and Claude Code executes the opening headless design turn (`启动`, `探询开始`, single focused question) while respecting the no-companion-server constraint. Companion browser server execution (`not-run`), multi-turn convergence to a saved design doc, ZCode (`HOLD` timeout), and Codex (`HOLD` usage limit) remain unverified.
