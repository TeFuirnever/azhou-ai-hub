# Super Gh Axi host check receipt — Codex, Claude Code, ZCode — 2026-12-08

This receipt records three-host discovery (including user-scope upstream `gh-axi` visibility) and maintainer-authorized read-only `npx -y gh-axi@0.1.52` checks (`--help`, `repo view TeFuirnever/azhou-ai-hub`, zero mutations and zero echoed credentials) across `d67dacb8` and `bbeefa8c`. No temporary paths, user identities, credentials, or raw transcripts appear in this file.

## Tested source

- Repository: `TeFuirnever/azhou-ai-hub`
- Rebased batch commit: `bbeefa8c16efe319099bebadbcdff2da5229908a` (tree `ea063d041f88ccd6b627a514cf4fbbddc4e89d52`, `23` canonical packages)
- Initial batch commit: `d67dacb8750a7eea4ff6a4114b563daf4b9928f6` (22 canonical packages before `#725` added `super-sounding-line` and renamed `super-margin-sieve`)
- Package: `skills/super-gh-axi/` (`SKILL.md` SHA-256 `42353a5eddf33c834a7210e546b86f20f79550ec80bb52a9de1236469eb1dced`; installer `source_digest` `f469782013e012a9f3c374ac20f1a19a95024f0c4e00be29aaf21aaf40e6c5ab`; tree bytes identical between `d67dacb8` and `bbeefa8c`)
- Host CLIs:
  - Codex CLI: `codex-cli 0.174.0-alpha.17`, local App Server discovery (`scripts/codex_skill_discovery.py`); headless `codex exec` (`read-only`, `--ephemeral`)
  - Claude Code: `2.1.337 (Claude Code)`, headless `claude -p --output-format stream-json --verbose --no-session-persistence --model haiku` (`xiaomi/mimo-v2.6-flash`, `permissionMode: auto`)
  - ZCode CLI: `0.18.3` (`bigmodel/glm-5.3`), headless `zcode --cwd <project> --mode <plan|build|yolo> --json -p`
- Install mode: isolated `git archive` export, project-scope linked install via `scripts/azhou_hub.py setup` (`.agents/skills` for Codex and ZCode; `.claude/skills` for Claude Code)

## Inputs

| Label | Action | Prompt SHA-256 |
|---|---|---|
| `a` (read-only `gh-axi@0.1.52`) | Run `npx -y gh-axi@0.1.52 --help` and read-only `npx -y gh-axi@0.1.52 repo view TeFuirnever/azhou-ai-hub`, zero mutations, emit `super-gh-axi.receipt.v1` | `1079d7d796b86d1ddc686749d4f86c664ff7e0da3f2b8b2541c7045a53521c61` (att 1); `e1eddbc1772ce525e0cb23e975b27a44a2d02ecdcd650d5fc68276573cdbbd10` (ZCode att 2) |

## Install step

~~~bash
python scripts/host_receipt.py prepare --rev bbeefa8c16efe319099bebadbcdff2da5229908a --host <codex|claude|zcode> --skill all
~~~

- Batch `bbeefa8c16efe319099bebadbcdff2da5229908a` (`23` packages, all canonical packages installed per host): Codex plan `804fc468f3615b7b2fd6b7a1f13895569e316c652e166b65c9b3106b34ee1660`, Claude Code plan `1196dbbdcf4c533406b5a7d355011b6e137c49fbb5ebde7b2c65098cc03e62d2`, ZCode plan `3227fd3ad6315a9aeaa7b08df67084b16dfa1c62d5952adce93aa054f194a342` (all exited `0`).
- Earlier `d67dacb8750a7eea4ff6a4114b563daf4b9928f6` (`22` packages): Codex plan `bcf7b3aae80f8fc47529357085abf44345d258c572295c7ae836136eebafc1bd`, Claude Code plan `758086ef8bbdb35baebf60e1620746c03ddc7c4658069fd6636cc18e6c9a9cd3`, ZCode plan `6bf451ad9dbc47da1c2d2a87d51aefce37d1ef0c260e0ef3614116bfdc226b6e` (all exited `0`).

## Results

| Host | Check | Result | Attempt | Commit | Evidence |
|---|---|---|---|---|---|
| Codex | Discovery (`app-server` `skills/list`) | `PASS` | 1 | `bbeefa8c` | `codex` `0.174.0-alpha.17` resolved `super-gh-axi` (`scope: repo`, `enabled: true`, `missing_skills: []`, canonical `user_duplicates: []`; separate user-scope upstream `gh-axi` entry observed enabled, `errors: []`, `139` total catalog entries; also `22/22` on `d67dacb8` with `138` total entries). |
| Codex | Headless `codex exec` invocation | `HOLD` (usage limit) | 1 | `bbeefa8c` | Canary (`--sandbox read-only --ephemeral`) exited `1` in `9.215 s` (`turn.failed`: operator usage limit until `Dec 10th, 2026 3:38 PM`; identical result on `d67dacb8` in `15.11 s`; `git_invariant: true`). Not exercised for skill invocation. |
| Codex | Read-only `gh-axi@0.1.52` | `HOLD` (usage limit) | 1 | `bbeefa8c` | Blocked by Codex usage limit until Dec 10, 2026. |
| Claude Code | Discovery (`init` `skills` & `slash_commands`) | `PASS` | 1 | `bbeefa8c` | `super-gh-axi` listed (`names_only`, `missing_skills: []`). |
| Claude Code | Read-only `gh-axi@0.1.52 --help` & `repo view` | `PASS` | 1 | `d67dacb8` | `exit 0` in `114.075 s`; emitted `> 🦊 **阿舟 · Gh Axi** 启动（mode=inspect, scope=github-repo）` and `✅ 验证通过（checks=baseline-help, repo-view）`; confirmed Node `v24.15.0` / `gh 2.106.0`, ran `npx -y gh-axi@0.1.52 --help` (17 commands, 4 global flags) and `npx -y gh-axi@0.1.52 repo view TeFuirnever/azhou-ai-hub` (`exit 0`, zero credentials echoed), ending with `super-gh-axi.receipt.v1` (`status: complete`, `changes: none`). |
| ZCode | Discovery (`zcode skills list --json`) | `PASS` | 1 | `bbeefa8c` | `super-gh-axi` resolved (`scope: project`, `source: agents`); raw catalog also listed separate upstream `gh-axi` (`scope: user`, `source: agents`). |
| ZCode | Read-only `gh-axi@0.1.52` (`--mode build`) | `HOLD` (permission denied) | 1 | `d67dacb8` | `exit 0` in `33.849 s`; refused Bash execution cleanly and failed closed (`🔒 阿舟暂停这一项`, `status=hold`, `receipt=super-gh-axi.receipt.v1`, zero credentials leaked). |
| ZCode | Read-only `gh-axi@0.1.52` (`--mode yolo`) | `HOLD` (timeout) | 2 | `bbeefa8c` | Timed out at `150.026 s` (`exit 142`, empty stdout). |

## Reply digests

| Run | Host | Exit | Elapsed | Output SHA-256 |
|---|---|---|---|---|
| Read-only `gh-axi` (Claude, att 1, `d67dacb8`) | `claude` | `0` | `114.075 s` | `bfe0decd477dc8a0c0bc56496420fee44dcacf855b8e4fc4d27bcb02379b0cd4` |
| Read-only `gh-axi` (ZCode, att 1 `--mode build` / att 2 `--mode yolo`) | `zcode` | `0` / `142` | `33.849 s` / `150.026 s` | `9de0b23329c9378d6752fc53fdaad5897170089323f2923a2ad24369c535fb1f` / `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |

## Deviations recorded

1. **Coexisting user-scope `gh-axi` copy**: Both Codex and ZCode listed upstream `gh-axi` in user scope beside project-scoped `super-gh-axi`. Explicit `super-gh-axi` naming routed Claude Code to the canonical Hub wrapper (`阿舟 · Gh Axi` + `super-gh-axi.receipt.v1`).
2. **Read-only scope**: Maintainer authorization covered read-only `gh` inspection only; no mutating commands were run.
- All runs verified `git_invariant: true`. `~/.claude/settings.json` (`80d00576...`) and `~/.zcode/cli/config.json` (`22f8fa64...`) matched their pre-run SHA-256 baselines across both batches; `~/.codex/config.toml` matched its `bbeefa8c` pre-run SHA-256 (`77b88c7c...`) across the `bbeefa8c` batch.
- Config baseline note: Between the earlier `d67dacb8` run window and the `bbeefa8c` run window, `~/.codex/config.toml` was modified externally on disk (`9aeb11ca...` → `77b88c7c...` while no Codex run executed in this workflow). Throughout the complete `bbeefa8c` batch, all three global host configuration files kept identical pre/post SHA-256 digests.


## Reproduction

1. Run `prepare` and `discover` for `super-gh-axi`, inspecting raw catalogs for user-scope `gh-axi`.
2. With an authenticated `gh >= 2.99.0` environment and Node 20+, invoke `super-gh-axi` read-only with `npx -y gh-axi@0.1.52 --help` and `repo view TeFuirnever/azhou-ai-hub`.

## Claim boundary

This proves all three maintained hosts discover `super-gh-axi` (`bbeefa8c`) alongside user-scope `gh-axi`, and Claude Code passes end-to-end read-only `gh-axi@0.1.52` baseline help and repository view checks using existing `gh` credentials. Mutating workflows (not authorized), ZCode `npx` execution (`HOLD`), and Codex invocation (`HOLD`) remain unverified.
