# Super Ask Azhou host check receipt — Codex, Claude Code, ZCode — 2026-12-08

This receipt records three-host discovery and verbatim `README.md` Try Ask Azhou routing query checks (`super-archify` expectation) across `d67dacb8` and `bbeefa8c` (after `#725` added `super-sounding-line` and renamed `super-margin-sieve` in the generated routing index). No temporary paths, user identities, credentials, or raw transcripts appear in this file.

## Tested source

- Repository: `TeFuirnever/azhou-ai-hub`
- Rebased batch commit: `bbeefa8c16efe319099bebadbcdff2da5229908a` (tree `ea063d041f88ccd6b627a514cf4fbbddc4e89d52`, `23` canonical packages)
- Initial batch commit: `d67dacb8750a7eea4ff6a4114b563daf4b9928f6` (22 canonical packages before `#725` added `super-sounding-line` and renamed `super-margin-sieve`)
- Package: `skills/super-ask-azhou/` (`SKILL.md` SHA-256 `5bbd55e0d0e2e0aaf6bfeec73981d62a5017680ba7a8c099044d330052f14a46`; installer `source_digest` `1d3ca3226eb2424341714b58f10a8e40ae84613b149dc94370136aee6a66b96b`; differs from `d67dacb8` (`SKILL.md` `d870b89f25eaf4069687c2d924a2484ccf84d638e5558c3bf81183da6b023b83` due to updated generated routing index in `#725`))
- Host CLIs:
  - Codex CLI: `codex-cli 0.174.0-alpha.17`, local App Server discovery (`scripts/codex_skill_discovery.py`); headless `codex exec` (`read-only`, `--ephemeral`)
  - Claude Code: `2.1.337 (Claude Code)`, headless `claude -p --output-format stream-json --verbose --no-session-persistence --model haiku` (`xiaomi/mimo-v2.6-flash`, `permissionMode: auto`)
  - ZCode CLI: `0.18.3` (`bigmodel/glm-5.3`), headless `zcode --cwd <project> --mode <plan|build|yolo> --json -p`
- Install mode: isolated `git archive` export, project-scope linked install via `scripts/azhou_hub.py setup` (`.agents/skills` for Codex and ZCode; `.claude/skills` for Claude Code)

## Inputs

| Label | Action | Prompt SHA-256 |
|---|---|---|
| `a` (`README.md:48` verbatim query) | `$super-ask-azhou I have a Mermaid diagram and want to turn it into an interactive architecture diagram. Which Hub Skill should I use?` | `57fac0621e4a62feacda018ce3630f742ca4f7725fcdc99c85d5eeee6963f74e` |

## Install step

~~~bash
python scripts/host_receipt.py prepare --rev bbeefa8c16efe319099bebadbcdff2da5229908a --host <codex|claude|zcode> --skill all
~~~

- Batch `bbeefa8c16efe319099bebadbcdff2da5229908a` (`23` packages, all canonical packages installed per host): Codex plan `804fc468f3615b7b2fd6b7a1f13895569e316c652e166b65c9b3106b34ee1660`, Claude Code plan `1196dbbdcf4c533406b5a7d355011b6e137c49fbb5ebde7b2c65098cc03e62d2`, ZCode plan `3227fd3ad6315a9aeaa7b08df67084b16dfa1c62d5952adce93aa054f194a342` (all exited `0`).
- Earlier `d67dacb8750a7eea4ff6a4114b563daf4b9928f6` (`22` packages): Codex plan `bcf7b3aae80f8fc47529357085abf44345d258c572295c7ae836136eebafc1bd`, Claude Code plan `758086ef8bbdb35baebf60e1620746c03ddc7c4658069fd6636cc18e6c9a9cd3`, ZCode plan `6bf451ad9dbc47da1c2d2a87d51aefce37d1ef0c260e0ef3614116bfdc226b6e` (all exited `0`).

## Results

| Host | Check | Result | Attempt | Commit | Evidence |
|---|---|---|---|---|---|
| Codex | Discovery (`app-server` `skills/list`) | `PASS` | 1 | `bbeefa8c` | `codex` `0.174.0-alpha.17` resolved `super-ask-azhou` (`scope: repo`, `enabled: true`, `missing_skills: []`, `user_duplicates: []`, `errors: []`, `139` total catalog entries; also `22/22` on `d67dacb8` with `138` total entries). |
| Codex | Headless `codex exec` invocation | `HOLD` (usage limit) | 1 | `bbeefa8c` | Canary (`--sandbox read-only --ephemeral`) exited `1` in `9.215 s` (`turn.failed`: operator usage limit until `Dec 10th, 2026 3:38 PM`; identical result on `d67dacb8` in `15.11 s`; `git_invariant: true`). Not exercised for skill invocation. |
| Codex | Verbatim `README.md` routing query | `HOLD` (usage limit) | 1 | `bbeefa8c` | Blocked by Codex account usage limit until Dec 10, 2026. |
| Claude Code | Discovery (`init` `skills` & `slash_commands`) | `PASS` | 1 | `bbeefa8c` | `super-ask-azhou` listed (`names_only`, `missing_skills: []`). |
| Claude Code | Verbatim `README.md` query (`d67dacb8`) | `PASS` | 1 | `d67dacb8` | `exit 0` in `19.339 s`; first line: `🦊 Ask Azhou recommends super-archify`, accurately contrasting `super-diagram-design` (static export) vs `super-archify` (interactive HTML map). |
| Claude Code | Verbatim `README.md` query (`bbeefa8c`) | `PASS` | 1 | `bbeefa8c` | `exit 0` in `57.195 s`; first line: `🦊 Ask Azhou recommends super-archify`, again recommending `super-archify` against the updated 23-skill catalog (`super-sounding-line` + `super-margin-sieve` present). |
| ZCode | Discovery (`zcode skills list --json`) | `PASS` | 1 | `bbeefa8c` | `super-ask-azhou` resolved (`scope: project`, `source: agents`, `resolved_in_project: true`, `user_duplicates: []`). |
| ZCode | Verbatim `README.md` query (`--mode plan`, `d67dacb8`) | `PASS` | 1 | `d67dacb8` | `exit 0` in `28.112 s`; first line: `🦊 Ask Azhou recommends **super-archify**`, accurately contrasting `super-diagram-design` and `super-excalidraw-diagram`. |
| ZCode | Verbatim `README.md` query (`--mode plan`, `bbeefa8c`) | `HOLD` (timeout) | 1 | `bbeefa8c` | Timed out at `120.033 s` (`exit 142`, empty stdout). |

## Reply digests

| Run | Host | Exit | Elapsed | Output SHA-256 |
|---|---|---|---|---|
| Query `a` (Claude, att 1 `d67dacb8`) | `claude` | `0` | `19.339 s` | `c0e07238ce029b59e8a1e245d4dbc988c968cb6c1879ca773f6cbf59ec29fed9` |
| Query `a` (Claude, att 1 `bbeefa8c`) | `claude` | `0` | `57.195 s` | `bc10cb5a03b4630f81f93c18ca0f01fa9d80ca7bdc2fb9c1f129620b4b936f80` |
| Query `a` (ZCode, att 1 `--mode plan`, `d67dacb8`) | `zcode` | `0` | `28.112 s` | `8da3b8d7cc4528e2e326f278e035fda7fa3b1da5f76e25d9efcb35d291bf8e96` |
| Query `a` (ZCode, att 1 `--mode plan`, `bbeefa8c`) | `zcode` | `142` | `120.033 s` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` (empty) |

## Deviations recorded

1. **README expectation confirmed on two hosts**: Both Claude Code (tested on both `d67dacb8` and current `bbeefa8c`) and ZCode (`d67dacb8`) returned `super-archify` for the verbatim `README.md` example, so `README.md` and `README.zh-CN.md` require no adjustment for falsification.
2. **ZCode `bbeefa8c` timeout**: The `bbeefa8c` re-check on ZCode timed out at `120.033 s` (`HOLD`), leaving `bbeefa8c` ZCode routing unconfirmed relative to the passing `d67dacb8` ZCode run and `bbeefa8c` Claude Code run.
- All runs verified `git_invariant: true`. `~/.claude/settings.json` (`80d00576...`) and `~/.zcode/cli/config.json` (`22f8fa64...`) matched their pre-run SHA-256 baselines across both batches; `~/.codex/config.toml` matched its `bbeefa8c` pre-run SHA-256 (`77b88c7c...`) across the `bbeefa8c` batch.
- Config baseline note: Between the earlier `d67dacb8` run window and the `bbeefa8c` run window, `~/.codex/config.toml` was modified externally on disk (`9aeb11ca...` → `77b88c7c...` while no Codex run executed in this workflow). Throughout the complete `bbeefa8c` batch, all three global host configuration files kept identical pre/post SHA-256 digests.


## Reproduction

1. Run `prepare` and `discover` for `super-ask-azhou` (all 23 packages installed).
2. Run headless `invoke` with the verbatim `README.md` Try Ask Azhou prompt.

## Claim boundary

This proves all three maintained hosts discover `super-ask-azhou` (`bbeefa8c`), Claude Code routes the `README.md` Mermaid-to-interactive-diagram query to `super-archify` on both `d67dacb8` and `bbeefa8c`, and ZCode routes it to `super-archify` on `d67dacb8`. ZCode `bbeefa8c` routing re-run (`HOLD` timeout) and Codex live routing (`HOLD` usage limit) remain unverified.
