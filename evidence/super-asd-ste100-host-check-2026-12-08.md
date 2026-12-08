# Super ASD-STE100 host check receipt — Codex, Claude Code, ZCode — 2026-12-08

This receipt records three-host discovery, strict-mode ASD-STE100 rewrite invocations, and independent `scripts/ste-lint.py` verification across `d67dacb8` and `bbeefa8c`. No temporary paths, user identities, credentials, or raw transcripts appear in this file.

## Tested source

- Repository: `TeFuirnever/azhou-ai-hub`
- Rebased batch commit: `bbeefa8c16efe319099bebadbcdff2da5229908a` (tree `ea063d041f88ccd6b627a514cf4fbbddc4e89d52`, `23` canonical packages)
- Initial batch commit: `d67dacb8750a7eea4ff6a4114b563daf4b9928f6` (22 canonical packages before `#725` added `super-sounding-line` and renamed `super-margin-sieve`)
- Package: `skills/super-asd-ste100/` (`SKILL.md` SHA-256 `0cfd2f80e0db7ddeb8f9081b7477cc6a41c32749c21459bc1066624f5fc99697`; installer `source_digest` `9c06cab730ffb76c26754127b4913331f33be887217278b71d6758e027a121f9`; tree bytes identical between `d67dacb8` and `bbeefa8c`)
- Host CLIs:
  - Codex CLI: `codex-cli 0.174.0-alpha.17`, local App Server discovery (`scripts/codex_skill_discovery.py`); headless `codex exec` (`read-only`, `--ephemeral`)
  - Claude Code: `2.1.337 (Claude Code)`, headless `claude -p --output-format stream-json --verbose --no-session-persistence --model haiku` (`xiaomi/mimo-v2.6-flash`, `permissionMode: auto`)
  - ZCode CLI: `0.18.3` (`bigmodel/glm-5.3`), headless `zcode --cwd <project> --mode <plan|build|yolo> --json -p`
- Install mode: isolated `git archive` export, project-scope linked install via `scripts/azhou_hub.py setup` (`.agents/skills` for Codex and ZCode; `.claude/skills` for Claude Code)

## Inputs

| Label | Action | Prompt SHA-256 |
|---|---|---|
| `a` (strict rewrite + lint) | Rewrite supplied dense error sentence in strict mode, write `./rewritten.txt`, run `scripts/ste-lint.py ./rewritten.txt` | `32bd184fef3b7987bccab90e0290c1660839a2927d45a543b4ea1f1e929626d2` (Claude); `67105a1e3db6e20aec87ad58e66bf2c3c0828cc0ee5c0f8c628d12d913f2a388` (ZCode att 1); `9699f3a3429939835836df68989354d3f5f97950e576fbfb3e292f8278182d1d` (ZCode att 2) |

## Install step

~~~bash
python scripts/host_receipt.py prepare --rev bbeefa8c16efe319099bebadbcdff2da5229908a --host <codex|claude|zcode> --skill all
~~~

- Batch `bbeefa8c16efe319099bebadbcdff2da5229908a` (`23` packages, all canonical packages installed per host): Codex plan `804fc468f3615b7b2fd6b7a1f13895569e316c652e166b65c9b3106b34ee1660`, Claude Code plan `1196dbbdcf4c533406b5a7d355011b6e137c49fbb5ebde7b2c65098cc03e62d2`, ZCode plan `3227fd3ad6315a9aeaa7b08df67084b16dfa1c62d5952adce93aa054f194a342` (all exited `0`).
- Earlier `d67dacb8750a7eea4ff6a4114b563daf4b9928f6` (`22` packages): Codex plan `bcf7b3aae80f8fc47529357085abf44345d258c572295c7ae836136eebafc1bd`, Claude Code plan `758086ef8bbdb35baebf60e1620746c03ddc7c4658069fd6636cc18e6c9a9cd3`, ZCode plan `6bf451ad9dbc47da1c2d2a87d51aefce37d1ef0c260e0ef3614116bfdc226b6e` (all exited `0`).

## Results

| Host | Check | Result | Attempt | Commit | Evidence |
|---|---|---|---|---|---|
| Codex | Discovery (`app-server` `skills/list`) | `PASS` | 1 | `bbeefa8c` | `codex` `0.174.0-alpha.17` resolved `super-asd-ste100` (`scope: repo`, `enabled: true`, `missing_skills: []`, `user_duplicates: []`, `errors: []`, `139` total catalog entries; also `22/22` on `d67dacb8` with `138` total entries). |
| Codex | Headless `codex exec` invocation | `HOLD` (usage limit) | 1 | `bbeefa8c` | Canary (`--sandbox read-only --ephemeral`) exited `1` in `9.215 s` (`turn.failed`: operator usage limit until `Dec 10th, 2026 3:38 PM`; identical result on `d67dacb8` in `15.11 s`; `git_invariant: true`). Not exercised for skill invocation. |
| Codex | Strict rewrite + `ste-lint.py` | `HOLD` (usage limit) | 1 | `bbeefa8c` | Not exercised due to Codex account usage limit until Dec 10, 2026. |
| Claude Code | Discovery (`init` `skills` & `slash_commands`) | `PASS` | 1 | `bbeefa8c` | `super-asd-ste100` listed (`names_only`, `missing_skills: []`). |
| Claude Code | Strict rewrite + `ste-lint.py` + independent lint | `PASS` | 1 | `d67dacb8` | `exit 0` in `31.28 s`; emitted `> 🦊 **阿舟 · ASD-STE100 启动**（mode=strict, scope=text）`, wrote `./rewritten.txt` (`144` B, SHA-256 `d8ce4851308d5995`, active voice two-sentence rewrite keeping modality `might`), emitted `✅ 验证通过` and `super-asd-ste100.receipt.v1` (`status: passed`). Independent `scripts/ste-lint.py rewritten.txt` exited `0` (`0 violations (0 hard, baseline 0), 24 words, 0.0 per 100 words`). |
| ZCode | Discovery (`zcode skills list --json`) | `PASS` | 1 | `bbeefa8c` | `super-asd-ste100` resolved (`scope: project`, `source: agents`, `resolved_in_project: true`, `user_duplicates: []`). |
| ZCode | Strict rewrite + `ste-lint.py` (`--mode build`) | `HOLD` (permission denied) | 1 | `d67dacb8` | `exit 0` in `58.059 s`; delivered clean strict inline rewrite, failed closed on missing Write/Bash permissions (`🔒 阿舟暂停这一项`, `super-asd-ste100.receipt.v1`, `status: hold`, `ste-lint: not-run`). |
| ZCode | Strict rewrite + `ste-lint.py` (`--mode yolo`) | `FAIL` (empty response) | 2 | `bbeefa8c` | `exit 0` in `133.657 s`; returned `response: ""` (`outputTokens: 34`) with `./rewritten.txt` missing; independent `ste-lint.py` reported `artifact_missing`. |

## Reply digests

| Run | Host | Exit | Elapsed | Output SHA-256 |
|---|---|---|---|---|
| Strict rewrite (Claude, att 1, `d67dacb8`) | `claude` | `0` | `31.28 s` | `d5b2aa2c20dfca0432eb2563fb183962e4ffc280c8d4a501f64576b9b6e444b7` |
| Strict rewrite (ZCode, att 1 `--mode build`, `d67dacb8`) | `zcode` | `0` | `58.059 s` | `361d0d23efd8c263528e071f69c396c7c3a243a9664c0a9d13a73dd85774b9da` |
| Strict rewrite (ZCode, att 2 `--mode yolo`, `bbeefa8c`) | `zcode` | `0` | `133.657 s` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` (empty) |

## Deviations recorded

1. **ZCode permission hold vs empty response**: Attempt 1 (`--mode build`) honored fail-closed file-write/Bash permissions while delivering the strict rewrite inline; Attempt 2 (`--mode yolo`) returned an empty `--json` response (`FAIL`).
- All runs verified `git_invariant: true`. `~/.claude/settings.json` (`80d00576...`) and `~/.zcode/cli/config.json` (`22f8fa64...`) matched their pre-run SHA-256 baselines across both batches; `~/.codex/config.toml` matched its `bbeefa8c` pre-run SHA-256 (`77b88c7c...`) across the `bbeefa8c` batch.
- Config baseline note: Between the earlier `d67dacb8` run window and the `bbeefa8c` run window, `~/.codex/config.toml` was modified externally on disk (`9aeb11ca...` → `77b88c7c...` while no Codex run executed in this workflow). Throughout the complete `bbeefa8c` batch, all three global host configuration files kept identical pre/post SHA-256 digests.


## Reproduction

1. Run `prepare` and `discover` for `super-asd-ste100`.
2. Run strict rewrite generating `rewritten.txt`, then verify with `python skills/super-asd-ste100/scripts/ste-lint.py rewritten.txt`.

## Claim boundary

This proves all three maintained hosts discover `super-asd-ste100` (`bbeefa8c`) and Claude Code passes end-to-end strict rewriting, `ste-lint.py` linting (`0` violations), and independent re-validation (`exit 0`). ZCode `ste-lint.py` execution (`HOLD`/`FAIL`) and Codex invocation (`HOLD` usage limit) remain unverified.
