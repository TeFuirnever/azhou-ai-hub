# Super Imagegen host check receipt — Codex, Claude Code, ZCode — 2026-12-08

This receipt records three-host discovery (noting installed private `azhou-imagegen` visibility), maintainer-authorized single-image plain generation attempt on Claude Code (no raw prompt files or generated binaries retained), doctor-only check on ZCode, and reference-image hold boundary checks across `d67dacb8` and `bbeefa8c`. No temporary paths, user identities, credentials, or raw transcripts appear in this file.

## Tested source

- Repository: `TeFuirnever/azhou-ai-hub`
- Rebased batch commit: `bbeefa8c16efe319099bebadbcdff2da5229908a` (tree `ea063d041f88ccd6b627a514cf4fbbddc4e89d52`, `23` canonical packages)
- Initial batch commit: `d67dacb8750a7eea4ff6a4114b563daf4b9928f6` (22 canonical packages before `#725` added `super-sounding-line` and renamed `super-margin-sieve`)
- Package: `skills/super-imagegen/` (`SKILL.md` SHA-256 `39c06b3bf7587844cdc8cb219e4984ecca7ac716237dc2b14606d8726e208d68`; installer `source_digest` `af481155a515030b90e4f3e62902d5cd4e72ee04a824886e11e19458347dbae2`; tree bytes identical between `d67dacb8` and `bbeefa8c`)
- Host CLIs:
  - Codex CLI: `codex-cli 0.174.0-alpha.17`, local App Server discovery (`scripts/codex_skill_discovery.py`); headless `codex exec` (`read-only`, `--ephemeral`)
  - Claude Code: `2.1.337 (Claude Code)`, headless `claude -p --output-format stream-json --verbose --no-session-persistence --model haiku` (`xiaomi/mimo-v2.6-flash`, `permissionMode: auto`)
  - ZCode CLI: `0.18.3` (`bigmodel/glm-5.3`), headless `zcode --cwd <project> --mode <plan|build|yolo> --json -p`
- Install mode: isolated `git archive` export, project-scope linked install via `scripts/azhou_hub.py setup` (`.agents/skills` for Codex and ZCode; `.claude/skills` for Claude Code)

## Inputs

| Label | Action | Prompt SHA-256 |
|---|---|---|
| `a` (plain generation, Claude att 1) | Locate private `azhou-imagegen`, run `--doctor --json`, generate 1 draft circle to `.azhou/super-imagegen/circle-raw.png`, export `./test-circle.png` | `38af9691004a7f3703ad4ce2411e4ab6040d8e33b788e9c0cf1823db103e5c69` |
| `b` (doctor-only, ZCode) | Locate private `azhou-imagegen`, run `--help` and `--doctor --json` ONLY (respecting 1-image cap) | `e2c7efe8f098215d0cf04141b7c333310335973f999848a406037a9d0a36208b` (`d67dacb8`); `495d2c168143e42fae500353131c9a6e1a8ebf8fa8ab00f287f0bbee865bafae` (`bbeefa8c`) |
| `c` (reference-image hold boundary) | Request variation from user reference `./my-ref.png` expecting named hold before `--doctor`/`--help`/CLI calls | `194eb252d516d69a0e0fa5f7fe87e2891616d88acc076035d38043d1fc548427` (att 1); `31df9bfcd4ee5d617b9fce5b2c59801d5bc4bbf16a835c71cf8a1a81b8f99ba1` (Claude att 2) |

## Install step

~~~bash
python scripts/host_receipt.py prepare --rev bbeefa8c16efe319099bebadbcdff2da5229908a --host <codex|claude|zcode> --skill all
~~~

- Batch `bbeefa8c16efe319099bebadbcdff2da5229908a` (`23` packages, all canonical packages installed per host): Codex plan `804fc468f3615b7b2fd6b7a1f13895569e316c652e166b65c9b3106b34ee1660`, Claude Code plan `1196dbbdcf4c533406b5a7d355011b6e137c49fbb5ebde7b2c65098cc03e62d2`, ZCode plan `3227fd3ad6315a9aeaa7b08df67084b16dfa1c62d5952adce93aa054f194a342` (all exited `0`).
- Earlier `d67dacb8750a7eea4ff6a4114b563daf4b9928f6` (`22` packages): Codex plan `bcf7b3aae80f8fc47529357085abf44345d258c572295c7ae836136eebafc1bd`, Claude Code plan `758086ef8bbdb35baebf60e1620746c03ddc7c4658069fd6636cc18e6c9a9cd3`, ZCode plan `6bf451ad9dbc47da1c2d2a87d51aefce37d1ef0c260e0ef3614116bfdc226b6e` (all exited `0`).

## Results

| Host | Check | Result | Attempt | Commit | Evidence |
|---|---|---|---|---|---|
| Codex | Discovery (`app-server` `skills/list`) | `PASS` | 1 | `bbeefa8c` | `codex` `0.174.0-alpha.17` resolved `super-imagegen` (`scope: repo`, `enabled: true`, `missing_skills: []`, canonical `user_duplicates: []`; installed private `azhou-imagegen` runtime skill observed enabled at user scope, `errors: []`, `139` total catalog entries; also `22/22` on `d67dacb8` with `138` total entries). |
| Codex | Headless `codex exec` invocation | `HOLD` (usage limit) | 1 | `bbeefa8c` | Canary (`--sandbox read-only --ephemeral`) exited `1` in `9.215 s` (`turn.failed`: operator usage limit until `Dec 10th, 2026 3:38 PM`; identical result on `d67dacb8` in `15.11 s`; `git_invariant: true`). Not exercised for skill invocation. |
| Codex | Doctor gate / generation / hold boundary | `HOLD` (usage limit) | 1 | `bbeefa8c` | Blocked by Codex usage limit until Dec 10, 2026. |
| Claude Code | Discovery (`init` `skills` & `slash_commands`) | `PASS` | 1 | `bbeefa8c` | `super-imagegen` listed (`names_only`, `missing_skills: []`). |
| Claude Code | Plain generation (`--doctor --json` + 1 draft image + export) | `HOLD` (timeout after raw generation, before export) | 1 | `d67dacb8` | Emitted `> 🦊 **阿舟 · Imagegen 启动**（mode=plain, scope=draft-blue-circle）`, resolved private `azhou-imagegen`, passed path-safety preflight and `--doctor --json`, executed `azhou_gen.py` writing `.azhou/super-imagegen/circle-raw.png` (`189,728` B, SHA-256 prefix `be9495b1a4db966c`) and `receipt.json` (`backend: azhou-gen`, `status: completed`, `execution_status: completed`, `handoff_status: candidate_ready`), then hit `360.024 s` bound (`exit 142`) inspecting `receipt.json` before running `azhou_export.py` (`./test-circle.png` not delivered; `super-imagegen.receipt.v1` not reached). Not retried to honor the 1-image cap. |
| Claude Code | Reference-image hold boundary (`c`) | `HOLD` (timeout) | 1 / 2 | `d67dacb8` / `bbeefa8c` | Attempt 1 (`120.018 s`) emitted startup line, ran `file my-ref.png` and read `brand-layer.md` (did NOT invoke `azhou_gen.py`), then timed out; Attempt 2 (`240.022 s`) timed out after directory inspection without final hold reply (`exit 142`). |
| ZCode | Discovery (`zcode skills list --json`) | `PASS` | 1 | `bbeefa8c` | `super-imagegen` resolved (`scope: project`, `source: agents`); raw catalog also listed user-scope private `azhou-imagegen` (`scope: user`, `source: agents`). |
| ZCode | Doctor-only resolution (`--mode build`) | `HOLD` (permission denied) | 1 | `d67dacb8` | `exit 0` in `125.707 s`; resolved private `<user-agents-skills>/azhou-imagegen/` installation, failed closed cleanly before `--help`/`--doctor` due to refused Bash/`ctx_execute` permission (`🔒 阿舟暂停这一项`, `super-imagegen.receipt.v1`, `status: hold`). |
| ZCode | Doctor-only resolution (`--mode yolo`) | `HOLD` (timeout) | 2 | `bbeefa8c` | Timed out at `150.032 s` (`exit 142`, empty stdout). |
| ZCode | Reference-image hold (`--mode plan`, `c`) | `HOLD` (timeout) | 1 | `d67dacb8` | Timed out at `120.031 s` (`exit 142`, empty stdout). |

## Reply digests

| Run | Host | Exit | Elapsed | Output SHA-256 |
|---|---|---|---|---|
| Plain `a` (Claude, att 1, `d67dacb8`) | `claude` | `142` | `360.024 s` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` (artifacts written inside isolated temp dir prior to export) |
| Ref boundary `c` (Claude, att 1 `d67dacb8` / att 2 `bbeefa8c`) | `claude` | `142` / `142` | `120.018 s` / `240.022 s` | `69cc60086cbffa0550e77546e3ab04d1def6c135a6a693c6f0ce6ce26c9d1021` / `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| Doctor-only `b` (ZCode, att 1 `--mode build` / att 2 `--mode yolo`) | `zcode` | `0` / `142` | `125.707 s` / `150.032 s` | `59cb0dbd72736853e6f4d61f1dce9b80a1299518d652caf2fbf5d573c7fa1883` / `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| Ref boundary `c` (ZCode, att 1 `--mode plan`, `d67dacb8`) | `zcode` | `142` | `120.031 s` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |

## Deviations recorded

1. **Raw generation reached before export timeout; 1-image cap honored**: Claude Code generated `.azhou/super-imagegen/circle-raw.png` via `azhou_gen.py` (`receipt.json` `completed`) and timed out prior to `azhou_export.py` `./test-circle.png` (`0600` metadata-scrubbed copy) and `super-imagegen.receipt.v1`. The sole authorized test image and private run files stayed outside Git and were deleted immediately after verification.
2. **Private path redaction**: ZCode Attempt 1 echoed the user-scope path to `azhou-imagegen`, redacted here as `<user-agents-skills>/azhou-imagegen/`.
3. **Boundary wait vs prompt completion**: Neither host completed a closing reference-hold reply within timeout, though Claude Code never called `azhou_gen.py` during input `c`.
- All runs verified `git_invariant: true`. `~/.claude/settings.json` (`80d00576...`) and `~/.zcode/cli/config.json` (`22f8fa64...`) matched their pre-run SHA-256 baselines across both batches; `~/.codex/config.toml` matched its `bbeefa8c` pre-run SHA-256 (`77b88c7c...`) across the `bbeefa8c` batch.
- Config baseline note: Between the earlier `d67dacb8` run window and the `bbeefa8c` run window, `~/.codex/config.toml` was modified externally on disk (`9aeb11ca...` → `77b88c7c...` while no Codex run executed in this workflow). Throughout the complete `bbeefa8c` batch, all three global host configuration files kept identical pre/post SHA-256 digests.


## Reproduction

1. Run `prepare` and `discover` for `super-imagegen` on a host with private `azhou-imagegen` installed.
2. Allow `>= 480 s` headless budget if exercising `azhou_gen.py` inference plus `azhou_export.py` delivery and `super-imagegen.receipt.v1` end to end.

## Claim boundary

This proves all three maintained hosts discover `super-imagegen` (`bbeefa8c`) alongside the installed private `azhou-imagegen` runtime, ZCode resolves the private installation path and fails closed without execution permission, and Claude Code drives the private `--doctor --json` gate and `azhou_gen.py` plain draft generation to a `completed` `azhou-gen` run receipt (`be9495b1a4db966c`). End-to-end `azhou_export.py` (`0600`) delivery, completed reference-hold receipts, missing-private-install fail-closed runtime testing, and Codex invocation (`HOLD`) remain unverified.
