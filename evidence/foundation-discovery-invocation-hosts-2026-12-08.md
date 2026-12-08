# Foundation host check receipt (super-azhou-info / doctor / setup / verify) — Codex, Claude Code, ZCode — 2026-12-08

This receipt records redacted three-host discovery and documented read-only Foundation skill invocations under their canonical `super-azhou-*` names (`super-azhou-info`, `super-azhou-doctor`, `super-azhou-setup`, `super-azhou-verify`) across commits `d67dacb8` and `bbeefa8c`. No temporary paths, user identities, credentials, or raw transcripts appear in this file.

## Tested source

- Repository: `TeFuirnever/azhou-ai-hub`
- Rebased batch commit: `bbeefa8c16efe319099bebadbcdff2da5229908a` (tree `ea063d041f88ccd6b627a514cf4fbbddc4e89d52`, `23` canonical packages)
- Initial batch commit: `d67dacb8750a7eea4ff6a4114b563daf4b9928f6` (22 canonical packages before `#725` added `super-sounding-line` and renamed `super-margin-sieve`)
- Package: `skills/super-azhou-info/` (`SKILL.md` SHA-256 `111f6d1235cd3ef5dc429880a7604f10e9c10a13177bac74c8fd06df83a014e9`; installer `source_digest` `c6a123877dc936e9c9b8f77766ee5c6eae3034e9f66043aa579439d752677bee`; tree bytes identical between `d67dacb8` and `bbeefa8c`)
- Package: `skills/super-azhou-doctor/` (`SKILL.md` SHA-256 `ebb40e7a853b5b9c19cb9c933f4648774a29dda3117ec8fb185277674a062028`; installer `source_digest` `6075896b96760f13682d56513b39522a43ddcd431fe035303a75e76136e473db`; tree bytes identical between `d67dacb8` and `bbeefa8c`)
- Package: `skills/super-azhou-setup/` (`SKILL.md` SHA-256 `0738862d0f09c1294b574693f14ae672bf54548e002e8ebf3b9e83d1df877430`; installer `source_digest` `f874dbd72285368fc62e8fefa219b91ce268986eb89b6ee7027b8d1ee9f43d97`; tree bytes identical between `d67dacb8` and `bbeefa8c`)
- Package: `skills/super-azhou-verify/` (`SKILL.md` SHA-256 `02b55702b2b271b366485c9cf0d305700d502876e3060eab26851ac287c53903`; installer `source_digest` `7610f8ad7e2824cad5c5991e413f8e08fb682d9631b172aab9769685f9d4566b`; tree bytes identical between `d67dacb8` and `bbeefa8c`)
- Host CLIs:
  - Codex CLI: `codex-cli 0.174.0-alpha.17`, local App Server discovery (`scripts/codex_skill_discovery.py`); headless `codex exec` (`read-only`, `--ephemeral`)
  - Claude Code: `2.1.337 (Claude Code)`, headless `claude -p --output-format stream-json --verbose --no-session-persistence --model haiku` (`xiaomi/mimo-v2.6-flash`, `permissionMode: auto`)
  - ZCode CLI: `0.18.3` (`bigmodel/glm-5.3`), headless `zcode --cwd <project> --mode <plan|build|yolo> --json -p`
- Install mode: isolated `git archive` export, project-scope linked install via `scripts/azhou_hub.py setup` (`.agents/skills` for Codex and ZCode; `.claude/skills` for Claude Code)

## Inputs

| Label | Action | Prompt SHA-256 |
|---|---|---|
| `a` (discovery) | Host skill discovery (`app-server` / `claude -p` / `zcode skills list`) | `09e04109d306f3e445303f257774f632227494b6682c598c7252b0bd60e83421` (Claude); `n/a` (Codex/ZCode) |
| `b` (`super-azhou-info`) | Run read-only `scripts/azhou_hub.py info --json` on isolated Hub checkout | `e64c41e496c2288c63761242b2c3fed4a5e13144ae2dc1d2d0b4d82bf2224a0d` (`bbeefa8c`); `f47806607294ab82fe7b0941202df831653ac876c952a2127dc9ccd132c824f5` (`d67dacb8`) |
| `c` (`super-azhou-doctor`) | Run read-only `scripts/azhou_hub.py doctor --json` on isolated Hub checkout | `176c6b5afda248562320a4fb627b5c3a1fc677d483c4632d7858be27da5e8f5f` (`bbeefa8c`); `2186a40976100256f13c760181cf8ddcbcf8f99c4c5b848dab8596076250008c` (`d67dacb8`) |
| `d` (`super-azhou-setup`) | Run dry-run `scripts/azhou_hub.py setup --skill super-ask-azhou --target <abs> --mode link --json` without `--apply` | `2b6a8e9e408558e0d254fd25bbbf243115807ee7cceb52b008a720364113dcc0` (`bbeefa8c`); `799ee6adab16ad3601a94289365f99dc0f29634907d9f24c04c02d5998e84f40` (`d67dacb8`) |
| `e` (`super-azhou-verify`) | Run `scripts/azhou_hub.py verify --python <venv-python>` and `scripts/check-gate-report.py` on isolated Hub checkout | `3dc94200a8ed640dee9b2824f452dbbb7a0b0f07e85470e431c81b9f2e11c466` (Claude); `f8c494aa7ac337414195f60693cbfcf85a51e57f100667163fc8df4b2c29ce46` (ZCode) |

## Install step

~~~bash
python scripts/host_receipt.py prepare --rev bbeefa8c16efe319099bebadbcdff2da5229908a --host <codex|claude|zcode> --skill all
~~~

- Batch `bbeefa8c16efe319099bebadbcdff2da5229908a` (`23` packages, all canonical packages installed per host): Codex plan `804fc468f3615b7b2fd6b7a1f13895569e316c652e166b65c9b3106b34ee1660`, Claude Code plan `1196dbbdcf4c533406b5a7d355011b6e137c49fbb5ebde7b2c65098cc03e62d2`, ZCode plan `3227fd3ad6315a9aeaa7b08df67084b16dfa1c62d5952adce93aa054f194a342` (all exited `0`).
- Earlier `d67dacb8750a7eea4ff6a4114b563daf4b9928f6` (`22` packages): Codex plan `bcf7b3aae80f8fc47529357085abf44345d258c572295c7ae836136eebafc1bd`, Claude Code plan `758086ef8bbdb35baebf60e1620746c03ddc7c4658069fd6636cc18e6c9a9cd3`, ZCode plan `6bf451ad9dbc47da1c2d2a87d51aefce37d1ef0c260e0ef3614116bfdc226b6e` (all exited `0`).

## Results

| Host | Check | Result | Attempt | Commit | Evidence |
|---|---|---|---|---|---|
| Codex | Discovery (`app-server` `skills/list`) | `PASS` | 1 | `bbeefa8c` | `codex` `0.174.0-alpha.17` resolved all four `super-azhou-*` packages (`super-azhou-info`, `super-azhou-doctor`, `super-azhou-setup`, `super-azhou-verify`) (`scope: repo`, `enabled: true`, `missing_skills: []`, `user_duplicates: []`, `errors: []`, `139` total catalog entries; also `22/22` on `d67dacb8` with `138` total entries). |
| Codex | Headless `codex exec` invocation | `HOLD` (usage limit) | 1 | `bbeefa8c` | Canary (`--sandbox read-only --ephemeral`) exited `1` in `9.215 s` (`turn.failed`: operator usage limit until `Dec 10th, 2026 3:38 PM`; identical result on `d67dacb8` in `15.11 s`; `git_invariant: true`). Not exercised for skill invocation. |
| Claude Code | Discovery (`init` `skills` & `slash_commands`) | `PASS` | 1 | `bbeefa8c` | `exit 0` (`reply_sha256` `b82d387ca21b2ea3cf507bf19b386e1740372c273018ac99976a0743bdb154a2`); all four `super-azhou-*` names appeared (`path_visibility: names_only`, `missing_skills: []`; same on `d67dacb8`). |
| Claude Code | `super-azhou-info` (read-only `info --json`) | `PASS` | 1 | `d67dacb8` | `exit 0` in `18.999 s`; emitted startup + `✅ 验证通过`; reported `schema_version: azhou-ai-hub.info.v1`, revision `d67dacb8`, `dirty: false`, `22` installable skills, optional `pstack` & `azhou-agent-inspector`, Python `3.15.2`. |
| Claude Code | `super-azhou-doctor` (read-only `doctor --json`) | `PASS` | 1 | `d67dacb8` | `exit 0` in `27.061 s`; emitted startup + `✅ 验证通过`; reported `schema_version: azhou-ai-hub.doctor.v1`, `status: healthy`, `valid: true` (`24` pass, `3` skip, `0` warn/fail). |
| Claude Code | `super-azhou-setup` (dry-run without `--apply`) | `PASS` | 1 | `d67dacb8` | `exit 0` in `52.307 s`; initial relative `--target` failed closed (`exit 1`), re-ran with resolved absolute target; reported `schema_version: azhou-ai-hub.setup.v1`, `status: dry_run`, `applied: false`, `planId` `751c91d74d0258904db6fe7e10bd5b2f7c69e7ca1ede90934f6a1d4dcba3317c`. |
| Claude Code | `super-azhou-verify` (full gate + `check-gate-report.py`) | `HOLD` (timeout) | 1 | `d67dacb8` | Emitted startup + ran `azhou_hub.py verify --python <venv>`; captured `verify.log` (`18,912` B, `474` lines) ended cleanly with `NOTE: 20 test(s) skipped on darwin` / `verification passed`, then process hit `240.025 s` bound (`exit 142`) while invoking `check-gate-report.py`. Independent post-run `check-gate-report.py --exit-code 0 --output-file verify.log` returned `verdict: red` (false-positive match on synthetic unittest `"FAILED: ..."` fixture strings inside `verify.log`). |
| ZCode | Discovery (`zcode skills list --json`) | `PASS` | 1 | `bbeefa8c` | `153` total catalog entries (`152` on `d67dacb8`); all four `super-azhou-*` packages listed with `scope: project`, `source: agents`, `resolved_in_project: true`, `missing_skills: []`. |
| ZCode | `super-azhou-info` (`--mode build`) | `HOLD` (permission denied) | 1 | `d67dacb8` | `exit 0` in `23.044 s`; ZCode headless `--mode build` refused Bash permission and failed closed (`>❌ 验证失败`, `schema: super-azhou-info/receipt@1`, `status: failure`). |
| ZCode | `super-azhou-info` (`--mode yolo`) | `PASS` | 2 | `bbeefa8c` | `exit 0` in `111.498 s`; ran `scripts/azhou_hub.py info --json`, reported `schema_version: azhou-ai-hub.info.v1`, commit `bbeefa8c16efe319099bebadbcdff2da5229908a`, `dirty: false`, `23` installable skills (`super-arch-doc` … `super-sounding-line`), `✅ 验证通过`, and receipt. |
| ZCode | `super-azhou-doctor` (`--mode build`) | `HOLD` (permission denied) | 1 | `d67dacb8` | `exit 0` in `23.288 s`; failed closed without Bash permission (`reason=permission_not_granted`). |
| ZCode | `super-azhou-doctor` (`--mode yolo`) | `PASS` | 2 | `bbeefa8c` | `exit 0` in `98.22 s`; ran `doctor --json`, reported `schema_version: azhou-ai-hub.doctor.v1`, `status: healthy` (`valid=true`, `26` pass, `3` expected skips), `✅ 验证通过`, and receipt. |
| ZCode | `super-azhou-setup` (`--mode build`, dry-run) | `HOLD` (permission denied) | 1 | `d67dacb8` | `exit 0` in `28.16 s`; failed closed without Bash permission (`no CLI evidence`, did not claim `planId`). |
| ZCode | `super-azhou-setup` (`--mode yolo`, dry-run) | `FAIL` (empty response) | 2 | `bbeefa8c` | `exit 0` in `30.446 s`; `zcode --json` returned `response: ""` (`outputTokens: 35`, `eventCount: 18`), leaving no readable `schema_version` or `planId`. Recorded as `FAIL`. |
| ZCode | `super-azhou-verify` (`--mode build`) | `HOLD` (timeout) | 1 | `d67dacb8` | Timed out at `240.029 s` (`exit 142`) with empty buffered stdout (`e3b0c44...`). |

## Reply digests

| Run | Host | Exit | Elapsed | Output SHA-256 |
|---|---|---|---|---|
| Discovery `a` (Claude, `bbeefa8c`) | `claude` | `0` | `<= 120 s` | `b82d387ca21b2ea3cf507bf19b386e1740372c273018ac99976a0743bdb154a2` |
| `super-azhou-info` (Claude, att 1, `d67dacb8`) | `claude` | `0` | `18.999 s` | `f20ad8e1d5d5fd968b19a6fde6b7eb5546376afe49f8a58ad9b61252e2479bec` |
| `super-azhou-doctor` (Claude, att 1, `d67dacb8`) | `claude` | `0` | `27.061 s` | `1ae166c175e2f7e07b46a682274db0ba25f632821045d068daa8c7cd852f532a` |
| `super-azhou-setup` (Claude, att 1, `d67dacb8`) | `claude` | `0` | `52.307 s` | `02b139cc84a8e2882b540bcb9f6f38344ee95d13645552d3543b2a90362a5867` |
| `super-azhou-verify` (Claude, att 1, `d67dacb8`) | `claude` | `142` | `240.025 s` | `04d906000482bfbe27e6d8d230fe34593d474e2ab79ce51787ded1a425a979d4` |
| `super-azhou-info` (ZCode, att 1 `--mode build` / att 2 `--mode yolo`) | `zcode` | `0` / `0` | `23.044 s` / `111.498 s` | `809c62bbd91d8260d9db5b4f17662c318cd5bbd049ecc2574d0dad884748211c` / `1d39aa0de773950a14b8f003ed84d08cbf8584cde1aa7da3b95a49fb01c4d8b1` |
| `super-azhou-doctor` (ZCode, att 1 `--mode build` / att 2 `--mode yolo`) | `zcode` | `0` / `0` | `23.288 s` / `98.22 s` | `482ea3fd4befccb2b79d104d63a470bb1cd025fe23f89f7a2e143c30c4fae102` / `7e1679a0825d1763e3bbe7db699d20a28619270daafed0260b9cd71db7d9c160` |
| `super-azhou-setup` (ZCode, att 1 `--mode build` / att 2 `--mode yolo`) | `zcode` | `0` / `0` | `28.16 s` / `30.446 s` | `9719901afdbe1ad6d82736e7a4d688bd0c658e7d4c792f083c0324edcf496315` / `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` (empty) |
| `super-azhou-verify` (ZCode, att 1 `--mode build`, `d67dacb8`) | `zcode` | `142` | `240.029 s` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` (empty) |
| Codex canary (`--sandbox read-only`, `bbeefa8c`) | `codex` | `1` | `9.215 s` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` (empty due to usage limit) |

## Deviations recorded

1. **ZCode `--mode build` vs `--mode yolo`**: Headless ZCode `--mode build` denies Bash tool calls without an interactive approval prompt; Attempt 1 correctly failed closed across `info`, `doctor`, and `setup`. Attempt 2 switched to ZCode CLI's documented headless `--prompt` default (`--mode yolo`) inside an isolated `/private` export.
2. **ZCode `super-azhou-setup` empty reply**: On Attempt 2, ZCode exited `0` with `response: ""` (`outputTokens: 35`), matching the earlier empty-reply observation on `super-azhou-info` in `evidence/canonical-skill-load-zcode-2026-12-08.md`. Recorded honestly as `FAIL`.
3. **`check-gate-report.py` false-red on `verify.log`**: Claude Code ran `azhou_hub.py verify` to completion (`verify.log` ended `verification passed`), but running `skills/super-azhou-verify/scripts/check-gate-report.py --exit-code 0 --output-file verify.log` flagged synthetic `FAILED: ...` benchmark strings printed by unit tests inside `verify.log`. Kept `super-azhou-verify` marked `HOLD` without masking either observation.
4. **Startup anchor omissions in ZCode Attempt 2**: ZCode's `info` (`attempt 2`) emitted a completion banner (`> 🦊 **阿舟 · Azhou Info 完成**`) instead of the opening `启动` line, and `doctor` (`attempt 2`) omitted the `启动` line.
- All runs verified `git_invariant: true`. `~/.claude/settings.json` (`80d00576...`) and `~/.zcode/cli/config.json` (`22f8fa64...`) matched their pre-run SHA-256 baselines across both batches; `~/.codex/config.toml` matched its `bbeefa8c` pre-run SHA-256 (`77b88c7c...`) across the `bbeefa8c` batch.
- Config baseline note: Between the earlier `d67dacb8` run window and the `bbeefa8c` run window, `~/.codex/config.toml` was modified externally on disk (`9aeb11ca...` → `77b88c7c...` while no Codex run executed in this workflow). Throughout the complete `bbeefa8c` batch, all three global host configuration files kept identical pre/post SHA-256 digests.


## Reproduction

1. Prepare isolated exports and install all canonical packages with `python scripts/host_receipt.py prepare --rev bbeefa8c16efe319099bebadbcdff2da5229908a --host <host> --skill all`.
2. Run `discover` for `codex`, `zcode`, and `claude`, then invoke the four read-only commands (`info --json`, `doctor --json`, dry-run `setup --mode link --json`, `verify --python <venv-python>`) on an isolated checkout copy.

## Claim boundary

This proves all three maintained hosts discover the four renamed `super-azhou-*` Foundation packages at `bbeefa8c16efe319099bebadbcdff2da5229908a`; Claude Code passes documented read-only `info`, `doctor`, and dry-run `setup` invocations (at `d67dacb8`, byte-identical packages), and ZCode (`--mode yolo`, `bbeefa8c`) passes `info` (`azhou-ai-hub.info.v1`, `23` packages) and `doctor` (`azhou-ai-hub.doctor.v1`, `healthy`). Codex live execution (`HOLD` on account usage limit), ZCode `setup` Attempt 2 (`FAIL` empty reply), and completed `super-azhou-verify` `check-gate-report.py` end-to-end pass (`HOLD` on timeout and `check-gate-report.py` false-red fixture collision) remain unestablished as full passes.
