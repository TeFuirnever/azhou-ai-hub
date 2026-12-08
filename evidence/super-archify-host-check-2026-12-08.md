# Super Archify host check receipt — Codex, Claude Code, ZCode — 2026-12-08

This receipt records three-host discovery and Node 18+ `archify.mjs finalize` verification for `super-archify` across `d67dacb8` and `bbeefa8c`. No temporary paths, user identities, credentials, or raw transcripts appear in this file.

## Tested source

- Repository: `TeFuirnever/azhou-ai-hub`
- Rebased batch commit: `bbeefa8c16efe319099bebadbcdff2da5229908a` (tree `ea063d041f88ccd6b627a514cf4fbbddc4e89d52`, `23` canonical packages)
- Initial batch commit: `d67dacb8750a7eea4ff6a4114b563daf4b9928f6` (22 canonical packages before `#725` added `super-sounding-line` and renamed `super-margin-sieve`)
- Package: `skills/super-archify/` (`SKILL.md` SHA-256 `6d4c24088823edad678bba507c9d53b706c86cae95c0dfaaac559998f2021ac3`; installer `source_digest` `c4b1d2d227e520bef0de9e99c51e89c29cf36d5bb2f0b60078918c2c7a87f31a`; tree bytes identical between `d67dacb8` and `bbeefa8c`)
- Host CLIs:
  - Codex CLI: `codex-cli 0.174.0-alpha.17`, local App Server discovery (`scripts/codex_skill_discovery.py`); headless `codex exec` (`read-only`, `--ephemeral`)
  - Claude Code: `2.1.337 (Claude Code)`, headless `claude -p --output-format stream-json --verbose --no-session-persistence --model haiku` (`xiaomi/mimo-v2.6-flash`, `permissionMode: auto`)
  - ZCode CLI: `0.18.3` (`bigmodel/glm-5.3`), headless `zcode --cwd <project> --mode <plan|build|yolo> --json -p`
- Install mode: isolated `git archive` export, project-scope linked install via `scripts/azhou_hub.py setup` (`.agents/skills` for Codex and ZCode; `.claude/skills` for Claude Code)

## Inputs

| Label | Action | Prompt SHA-256 |
|---|---|---|
| `a` (`finalize` 3-node architecture) | Author `./archify-input.json` and run `node <skill>/bin/archify.mjs finalize architecture ./archify-input.json ./archify-diagram.html --quality standard --json` | `c711923c5e984ece5593d1ea994a73daadc752412ea228893c7826318f88fd73` (Claude); `2e700519ab6118da1385ac2436e8e695cb5673e3e4358b1d66739a1683506b64` (ZCode att 1); `71d4e38f68ffb4b1ee0d147e16ca11c5af89083c327f2f7a726b244e073d54c8` (ZCode att 2) |

## Install step

~~~bash
python scripts/host_receipt.py prepare --rev bbeefa8c16efe319099bebadbcdff2da5229908a --host <codex|claude|zcode> --skill all
~~~

- Batch `bbeefa8c16efe319099bebadbcdff2da5229908a` (`23` packages, all canonical packages installed per host): Codex plan `804fc468f3615b7b2fd6b7a1f13895569e316c652e166b65c9b3106b34ee1660`, Claude Code plan `1196dbbdcf4c533406b5a7d355011b6e137c49fbb5ebde7b2c65098cc03e62d2`, ZCode plan `3227fd3ad6315a9aeaa7b08df67084b16dfa1c62d5952adce93aa054f194a342` (all exited `0`).
- Earlier `d67dacb8750a7eea4ff6a4114b563daf4b9928f6` (`22` packages): Codex plan `bcf7b3aae80f8fc47529357085abf44345d258c572295c7ae836136eebafc1bd`, Claude Code plan `758086ef8bbdb35baebf60e1620746c03ddc7c4658069fd6636cc18e6c9a9cd3`, ZCode plan `6bf451ad9dbc47da1c2d2a87d51aefce37d1ef0c260e0ef3614116bfdc226b6e` (all exited `0`).

## Results

| Host | Check | Result | Attempt | Commit | Evidence |
|---|---|---|---|---|---|
| Codex | Discovery (`app-server` `skills/list`) | `PASS` | 1 | `bbeefa8c` | `codex` `0.174.0-alpha.17` resolved `super-archify` (`scope: repo`, `enabled: true`, `missing_skills: []`, `user_duplicates: []`, `errors: []`, `139` total catalog entries; also `22/22` on `d67dacb8` with `138` total entries). |
| Codex | Headless `codex exec` invocation | `HOLD` (usage limit) | 1 | `bbeefa8c` | Canary (`--sandbox read-only --ephemeral`) exited `1` in `9.215 s` (`turn.failed`: operator usage limit until `Dec 10th, 2026 3:38 PM`; identical result on `d67dacb8` in `15.11 s`; `git_invariant: true`). Not exercised for skill invocation. |
| Codex | Node `finalize` + Chrome `browser-check` | `HOLD` (usage limit) | 1 | `bbeefa8c` | Blocked by Codex usage limit until Dec 10, 2026. |
| Claude Code | Discovery (`init` `skills` & `slash_commands`) | `PASS` | 1 | `bbeefa8c` | `super-archify` listed (`names_only`, `missing_skills: []`). |
| Claude Code | `archify.mjs finalize architecture` + Chrome `browser-check` | `PASS` | 1 | `d67dacb8` | `exit 0` in `78.522 s`; emitted `> 🦊 **阿舟 · Archify 启动**（mode=architecture, scope=minimal 3-node 示例）`; generated `archify-input.json` (`692` B, SHA-256 `43c00ced74279a41`) and `archify-diagram.html` (`919,561` B, SHA-256 `a29b228bceec61eb`) plus `finalize.json`, `finalize-summary.json`, `delivery.json`, and `browser-check.json`; `validate`, `deliver`, `check`, and real local Chrome `browser-check` all reported `pass` (`durationMs: 1820`, `visualReview: not-requested`, `diagnostics: 0`), with `super-archify.receipt.v1` and update notice (`3.3.0 -> 3.3.5`). |
| ZCode | Discovery (`zcode skills list --json`) | `PASS` | 1 | `bbeefa8c` | `super-archify` resolved (`scope: project`, `source: agents`, `resolved_in_project: true`, `user_duplicates: []`). |
| ZCode | `archify.mjs finalize` (`--mode build`) | `HOLD` (permission denied) | 1 | `d67dacb8` | `exit 0` in `45.741 s`; failed closed without Write/Bash permissions (`权限请求尚未获批`), withholding artifact writes and CLI run. |
| ZCode | `archify.mjs finalize` (`--mode yolo`) | `HOLD` (timeout) | 2 | `bbeefa8c` | Timed out at `180.03 s` (`exit 142`, empty stdout, no HTML created). |

## Reply digests

| Run | Host | Exit | Elapsed | Output SHA-256 |
|---|---|---|---|---|
| `finalize` (Claude, att 1, `d67dacb8`) | `claude` | `0` | `78.522 s` | `429c54421d3951ec4ceab2266ea5956f38019a15cac03638bfb44fc3769f02b4` |
| `finalize` (ZCode, att 1 `--mode build` / att 2 `--mode yolo`) | `zcode` | `0` / `142` | `45.741 s` / `180.03 s` | `58814cdf3c49ca432b938f02bfc4033479e66aa6d587017a92fb410d08291272` / `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |

## Deviations recorded

1. **Automated `browser-check` vs visual review**: Claude Code's `finalize` pass executed real headless local Chrome automated checks (`browser-check: pass`) on Node `v24.15.0`, while perceptual screenshot review remained `visualReview: not-requested`.
2. **ZCode permission hold & timeout**: Attempt 1 (`--mode build`) failed closed on missing Write/Bash permission; Attempt 2 (`--mode yolo`) timed out at `180.03 s`.
3. **Output path redaction**: Temporary `<isolated-project>/archify-diagram.html` path in Claude Code's reply was redacted.
- All runs verified `git_invariant: true`. `~/.claude/settings.json` (`80d00576...`) and `~/.zcode/cli/config.json` (`22f8fa64...`) matched their pre-run SHA-256 baselines across both batches; `~/.codex/config.toml` matched its `bbeefa8c` pre-run SHA-256 (`77b88c7c...`) across the `bbeefa8c` batch.
- Config baseline note: Between the earlier `d67dacb8` run window and the `bbeefa8c` run window, `~/.codex/config.toml` was modified externally on disk (`9aeb11ca...` → `77b88c7c...` while no Codex run executed in this workflow). Throughout the complete `bbeefa8c` batch, all three global host configuration files kept identical pre/post SHA-256 digests.


## Reproduction

1. Run `prepare` and `discover` for `super-archify`.
2. Author a valid `architecture.schema.json` payload and run `node <skill>/bin/archify.mjs finalize architecture <input.json> <out.html> --quality standard --json` with Node 18+ and local Chrome available.

## Claim boundary

This proves all three maintained hosts discover `super-archify` (`bbeefa8c`) and Claude Code completes the full `finalize` pipeline (`validate`, `deliver`, `check`, automated Chrome `browser-check`, and `super-archify.receipt.v1`) on Node `v24.15.0`. Perceptual screenshot inspection (`not-requested`), ZCode execution (`HOLD`), and Codex invocation (`HOLD`) remain outside pass claims.
