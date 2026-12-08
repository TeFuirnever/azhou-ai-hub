# Super Diagram Design host check receipt — Codex, Claude Code, ZCode — 2026-12-08

This receipt records three-host discovery and headless HTML/SVG + `self_check.py` execution attempts for `super-diagram-design` across `d67dacb8` and `bbeefa8c` (`export_png.py` / Playwright explicitly `not-run`). No temporary paths, user identities, credentials, or raw transcripts appear in this file.

## Tested source

- Repository: `TeFuirnever/azhou-ai-hub`
- Rebased batch commit: `bbeefa8c16efe319099bebadbcdff2da5229908a` (tree `ea063d041f88ccd6b627a514cf4fbbddc4e89d52`, `23` canonical packages)
- Initial batch commit: `d67dacb8750a7eea4ff6a4114b563daf4b9928f6` (22 canonical packages before `#725` added `super-sounding-line` and renamed `super-margin-sieve`)
- Package: `skills/super-diagram-design/` (`SKILL.md` SHA-256 `32354a0e617f6c465356325f490ce30e8b3166e9b6b2d1cfcd3d791cb77a4f1c`; installer `source_digest` `0ac5685e886572e21853e5c7baf431769fc2b7d988a13561709207a5894c79b4`; tree bytes identical between `d67dacb8` and `bbeefa8c`)
- Host CLIs:
  - Codex CLI: `codex-cli 0.174.0-alpha.17`, local App Server discovery (`scripts/codex_skill_discovery.py`); headless `codex exec` (`read-only`, `--ephemeral`)
  - Claude Code: `2.1.337 (Claude Code)`, headless `claude -p --output-format stream-json --verbose --no-session-persistence --model haiku` (`xiaomi/mimo-v2.6-flash`, `permissionMode: auto`)
  - ZCode CLI: `0.18.3` (`bigmodel/glm-5.3`), headless `zcode --cwd <project> --mode <plan|build|yolo> --json -p`
- Install mode: isolated `git archive` export, project-scope linked install via `scripts/azhou_hub.py setup` (`.agents/skills` for Codex and ZCode; `.claude/skills` for Claude Code)

## Inputs

| Label | Action | Prompt SHA-256 |
|---|---|---|
| `a` (3-node HTML + `self_check.py`, att 1) | Generate `./diagram.html` keeping default tokens `(e)` without Playwright PNG export, run `scripts/self_check.py` | `75bf1f7136256a735bd88a36095a5604eca2e8d7f311c6c169db7cbe271469fe` (Claude); `2a0ca29e936ed2bcae2dd5d0e2c6aecc89db0b14c5fdbd5a7126cee4a7265d58` (ZCode) |
| `b` (3-node HTML + `self_check.py`, att 2) | Bounded prompt without workflow/search helpers on `bbeefa8c16efe319099bebadbcdff2da5229908a` | `f937696830857e5f743528627bfffec6590f2ba3d177a2ca811d6716070ce0a7` (Claude); `e2061e9b7249ce0532cedf9db0850789fe6c7dc171bbc4ce407dab86ef82ce25` (ZCode) |

## Install step

~~~bash
python scripts/host_receipt.py prepare --rev bbeefa8c16efe319099bebadbcdff2da5229908a --host <codex|claude|zcode> --skill all
~~~

- Batch `bbeefa8c16efe319099bebadbcdff2da5229908a` (`23` packages, all canonical packages installed per host): Codex plan `804fc468f3615b7b2fd6b7a1f13895569e316c652e166b65c9b3106b34ee1660`, Claude Code plan `1196dbbdcf4c533406b5a7d355011b6e137c49fbb5ebde7b2c65098cc03e62d2`, ZCode plan `3227fd3ad6315a9aeaa7b08df67084b16dfa1c62d5952adce93aa054f194a342` (all exited `0`).
- Earlier `d67dacb8750a7eea4ff6a4114b563daf4b9928f6` (`22` packages): Codex plan `bcf7b3aae80f8fc47529357085abf44345d258c572295c7ae836136eebafc1bd`, Claude Code plan `758086ef8bbdb35baebf60e1620746c03ddc7c4658069fd6636cc18e6c9a9cd3`, ZCode plan `6bf451ad9dbc47da1c2d2a87d51aefce37d1ef0c260e0ef3614116bfdc226b6e` (all exited `0`).

## Results

| Host | Check | Result | Attempt | Commit | Evidence |
|---|---|---|---|---|---|
| Codex | Discovery (`app-server` `skills/list`) | `PASS` | 1 | `bbeefa8c` | `codex` `0.174.0-alpha.17` resolved `super-diagram-design` (`scope: repo`, `enabled: true`, `missing_skills: []`, `user_duplicates: []`, `errors: []`, `139` total catalog entries; also `22/22` on `d67dacb8` with `138` total entries). |
| Codex | Headless `codex exec` invocation | `HOLD` (usage limit) | 1 | `bbeefa8c` | Canary (`--sandbox read-only --ephemeral`) exited `1` in `9.215 s` (`turn.failed`: operator usage limit until `Dec 10th, 2026 3:38 PM`; identical result on `d67dacb8` in `15.11 s`; `git_invariant: true`). Not exercised for skill invocation. |
| Codex | HTML/SVG + `self_check.py` / Playwright `export_png.py` | `HOLD` (usage limit) / `not-run` | 1 | `bbeefa8c` | Codex `exec` blocked by account usage limit until Dec 10, 2026. |
| Claude Code | Discovery (`init` `skills` & `slash_commands`) | `PASS` | 1 | `bbeefa8c` | `super-diagram-design` listed (`names_only`, `missing_skills: []`). |
| Claude Code | HTML/SVG + `self_check.py` | `HOLD` (timeout) | 1 | `d67dacb8` | Emitted `🦊 阿舟 · Diagram Design 启动（mode=create, scope=diagram）` and stated 3-node light plan (`e`) before timing out at `180.022 s` (`exit 142`); `./diagram.html` not written. |
| Claude Code | HTML/SVG + `self_check.py` | `HOLD` (timeout) | 2 | `bbeefa8c` | Timed out at `240.02 s` (`exit 142`); `./diagram.html` not written; Playwright `export_png.py` `not-run`. |
| ZCode | Discovery (`zcode skills list --json`) | `PASS` | 1 | `bbeefa8c` | `super-diagram-design` resolved (`scope: project`, `source: agents`, `resolved_in_project: true`, `user_duplicates: []`). |
| ZCode | HTML/SVG + `self_check.py` (`--mode build` / `--mode yolo`) | `HOLD` (timeout) | 1 / 2 | `d67dacb8` / `bbeefa8c` | Attempt 1 (`--mode build`, `180.033 s`) and Attempt 2 (`--mode yolo`, `180.033 s`) timed out (`exit 142`) with empty stdout and no `./diagram.html`; Playwright `export_png.py` `not-run`. |

## Reply digests

| Run | Host | Exit | Elapsed | Output SHA-256 |
|---|---|---|---|---|
| Input `a` (Claude / ZCode `d67dacb8`) | `claude` / `zcode` | `142` / `142` | `180.022 s` / `180.033 s` | `4b461a21c7e654302b3bde8d503cc208feedbfc925912f0318131466a7490ba` / `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| Input `b` (Claude / ZCode `bbeefa8c`) | `claude` / `zcode` | `142` / `142` | `240.02 s` / `180.033 s` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` / `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` (empty) |

## Deviations recorded

1. **No delivered HTML artifact under timeouts**: Both hosts timed out reading the 51-type reference catalog and schematic rules before writing `./diagram.html` or invoking `scripts/self_check.py`. `scripts/export_png.py` (Playwright) remained `not-run`.
- All runs verified `git_invariant: true`. `~/.claude/settings.json` (`80d00576...`) and `~/.zcode/cli/config.json` (`22f8fa64...`) matched their pre-run SHA-256 baselines across both batches; `~/.codex/config.toml` matched its `bbeefa8c` pre-run SHA-256 (`77b88c7c...`) across the `bbeefa8c` batch.
- Config baseline note: Between the earlier `d67dacb8` run window and the `bbeefa8c` run window, `~/.codex/config.toml` was modified externally on disk (`9aeb11ca...` → `77b88c7c...` while no Codex run executed in this workflow). Throughout the complete `bbeefa8c` batch, all three global host configuration files kept identical pre/post SHA-256 digests.


## Reproduction

1. Run `prepare` and `discover` for `super-diagram-design`.
2. Provide a longer budget (`>= 360 s`) or pre-selected diagram template if re-testing headless HTML + `self_check.py`.

## Claim boundary

This proves all three maintained hosts discover `super-diagram-design` (`bbeefa8c`), and Claude Code starts the skill (`阿舟 · Diagram Design 启动`) with the style-guide option `(e)` plan at `d67dacb8750a7eea4ff6a4114b563daf4b9928f6`. End-to-end HTML delivery, `self_check.py` runtime execution, Playwright `export_png.py` (`not-run`), and Codex invocation (`HOLD`) remain unverified.
