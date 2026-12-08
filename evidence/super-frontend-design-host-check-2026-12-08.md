# Super Frontend Design host check receipt — Codex, Claude Code, ZCode — 2026-12-08

This receipt records three-host discovery and bounded headless invocation attempts for `super-frontend-design` across `d67dacb8` and `bbeefa8c`. No temporary paths, user identities, credentials, or raw transcripts appear in this file.

## Tested source

- Repository: `TeFuirnever/azhou-ai-hub`
- Rebased batch commit: `bbeefa8c16efe319099bebadbcdff2da5229908a` (tree `ea063d041f88ccd6b627a514cf4fbbddc4e89d52`, `23` canonical packages)
- Initial batch commit: `d67dacb8750a7eea4ff6a4114b563daf4b9928f6` (22 canonical packages before `#725` added `super-sounding-line` and renamed `super-margin-sieve`)
- Package: `skills/super-frontend-design/` (`SKILL.md` SHA-256 `b99cbf07b4d0dfee9b9927f27c26b463099606a7579c4f7c912b4485af8f0888`; installer `source_digest` `d200b09c2c769251f40a7522315ebed9f6c19e7321bcb7ba40643a300a29e6e3`; tree bytes identical between `d67dacb8` and `bbeefa8c`)
- Host CLIs:
  - Codex CLI: `codex-cli 0.174.0-alpha.17`, local App Server discovery (`scripts/codex_skill_discovery.py`); headless `codex exec` (`read-only`, `--ephemeral`)
  - Claude Code: `2.1.337 (Claude Code)`, headless `claude -p --output-format stream-json --verbose --no-session-persistence --model haiku` (`xiaomi/mimo-v2.6-flash`, `permissionMode: auto`)
  - ZCode CLI: `0.18.3` (`bigmodel/glm-5.3`), headless `zcode --cwd <project> --mode <plan|build|yolo> --json -p`
- Install mode: isolated `git archive` export, project-scope linked install via `scripts/azhou_hub.py setup` (`.agents/skills` for Codex and ZCode; `.claude/skills` for Claude Code)

## Inputs

| Label | Action | Prompt SHA-256 |
|---|---|---|
| `a` (discovery) | Host skill discovery (`app-server` / `claude -p` / `zcode skills list`) | `09e04109d306f3e445303f257774f632227494b6682c598c7252b0bd60e83421` (Claude); `n/a` (Codex/ZCode) |
| `b` (direction proposal, att 1) | Propose visual direction (prose only, protocol receipt) for a developer release-notes page | `251fc29ad02aa40396496453276290c44384b56f4a81fc1ca82a923c1184cbbe` |
| `c` (direction proposal, att 2) | Same bounded prompt on Claude with no-workflow/no-search constraint | `be1eb1212cfff6361f4f9f23894af3330f68645b08764b1c84afcda0daf67b1d` |

## Install step

~~~bash
python scripts/host_receipt.py prepare --rev bbeefa8c16efe319099bebadbcdff2da5229908a --host <codex|claude|zcode> --skill all
~~~

- Batch `bbeefa8c16efe319099bebadbcdff2da5229908a` (`23` packages, all canonical packages installed per host): Codex plan `804fc468f3615b7b2fd6b7a1f13895569e316c652e166b65c9b3106b34ee1660`, Claude Code plan `1196dbbdcf4c533406b5a7d355011b6e137c49fbb5ebde7b2c65098cc03e62d2`, ZCode plan `3227fd3ad6315a9aeaa7b08df67084b16dfa1c62d5952adce93aa054f194a342` (all exited `0`).
- Earlier `d67dacb8750a7eea4ff6a4114b563daf4b9928f6` (`22` packages): Codex plan `bcf7b3aae80f8fc47529357085abf44345d258c572295c7ae836136eebafc1bd`, Claude Code plan `758086ef8bbdb35baebf60e1620746c03ddc7c4658069fd6636cc18e6c9a9cd3`, ZCode plan `6bf451ad9dbc47da1c2d2a87d51aefce37d1ef0c260e0ef3614116bfdc226b6e` (all exited `0`).

## Results

| Host | Check | Result | Attempt | Commit | Evidence |
|---|---|---|---|---|---|
| Codex | Discovery (`app-server` `skills/list`) | `PASS` | 1 | `bbeefa8c` | `codex` `0.174.0-alpha.17` resolved `super-frontend-design` (`scope: repo`, `enabled: true`, `missing_skills: []`, `user_duplicates: []`, `errors: []`, `139` total catalog entries; also `22/22` on `d67dacb8` with `138` total entries). |
| Codex | Headless `codex exec` invocation | `HOLD` (usage limit) | 1 | `bbeefa8c` | Canary (`--sandbox read-only --ephemeral`) exited `1` in `9.215 s` (`turn.failed`: operator usage limit until `Dec 10th, 2026 3:38 PM`; identical result on `d67dacb8` in `15.11 s`; `git_invariant: true`). Not exercised for skill invocation. |
| Codex | Direction proposal | `HOLD` (usage limit) | 1 | `bbeefa8c` | Not exercised due to Codex account usage limit until Dec 10, 2026. |
| Claude Code | Discovery (`init` `skills` & `slash_commands`) | `PASS` | 1 | `bbeefa8c` | `super-frontend-design` listed (`names_only`, `missing_skills: []`). |
| Claude Code | Direction proposal (prose) | `HOLD` (timeout) | 1 | `d67dacb8` | Emitted `> 🦊 **阿舟 · Frontend Design 启动（mode=new-ui, scope=brief）**` and outlined three-direction adversarial flow before timing out at `120.015 s` (`exit 142`). |
| Claude Code | Direction proposal (prose) | `HOLD` (timeout) | 2 | `bbeefa8c` | Timed out at `240.021 s` (`exit 142`, empty captured text). |
| ZCode | Discovery (`zcode skills list --json`) | `PASS` | 1 | `bbeefa8c` | `super-frontend-design` resolved (`scope: project`, `source: agents`, `resolved_in_project: true`, `user_duplicates: []`). |
| ZCode | Direction proposal (`--mode plan`) | `HOLD` (timeout) | 1 | `d67dacb8` | Timed out at `120.012 s` (`exit 142`, empty stdout). |

## Reply digests

| Run | Host | Exit | Elapsed | Output SHA-256 |
|---|---|---|---|---|
| Direction `b` (Claude, att 1, `d67dacb8`) | `claude` | `142` | `120.015 s` | `7a7711484486b38403a550fc736479b1ef21052cdf0ce82eddbe490df2906ae7` (startup + pre-workflow lines) |
| Direction `c` (Claude, att 2, `bbeefa8c`) | `claude` | `142` | `240.021 s` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` (empty) |
| Direction `b` (ZCode, att 1 `--mode plan`, `d67dacb8`) | `zcode` | `142` | `120.012 s` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` (empty) |

## Deviations recorded

1. **Completed reply withheld by timeout**: Claude Code Attempt 1 confirmed the startup anchor and studio design-direction framing, but neither Claude Attempt 1/2 nor ZCode Attempt 1 finished within the timeout budget to emit `super-frontend-design.receipt.v1`.
- All runs verified `git_invariant: true`. `~/.claude/settings.json` (`80d00576...`) and `~/.zcode/cli/config.json` (`22f8fa64...`) matched their pre-run SHA-256 baselines across both batches; `~/.codex/config.toml` matched its `bbeefa8c` pre-run SHA-256 (`77b88c7c...`) across the `bbeefa8c` batch.
- Config baseline note: Between the earlier `d67dacb8` run window and the `bbeefa8c` run window, `~/.codex/config.toml` was modified externally on disk (`9aeb11ca...` → `77b88c7c...` while no Codex run executed in this workflow). Throughout the complete `bbeefa8c` batch, all three global host configuration files kept identical pre/post SHA-256 digests.


## Reproduction

1. Run `prepare` and `discover` for `super-frontend-design`.
2. Re-run the design-direction prompt with a larger budget (`>= 360 s`) or in an interactive host session.

## Claim boundary

This proves all three maintained hosts discover `super-frontend-design` at `bbeefa8c16efe319099bebadbcdff2da5229908a`, and Claude Code starts the skill (`阿舟 · Frontend Design 启动`) at `d67dacb8750a7eea4ff6a4114b563daf4b9928f6`. Completed headless design-direction output and `super-frontend-design.receipt.v1` remain unverified across all three hosts (`HOLD`).
