# Super Eli5 host check receipt — ZCode — 2026-12-08

This receipt records a redacted host discovery check and timed-out invocation attempts for `super-eli5` (v2 contract) on ZCode against commit `22b5c334`. No temporary paths, user identities, credentials, or raw transcripts appear in this file.

## Tested source

- Repository: `TeFuirnever/azhou-ai-hub`
- Commit: `22b5c334f046067a26b62261013347552ccd2db8` (tree `402f55fd6aab798f60daf150571a1c8de6afc5be`, exported via `git archive` outside the repository)
- Package: `skills/super-eli5/` (`SKILL.md` SHA-256 `9c1ce7c827be5c66e901e75a9010aa7ce03fc1fa8dd0e4beff5d130a03c4f2e4`; installer `source_digest` `78ce918db55b86d5b50b739e2620c8a9f64266ad76facbc96cb6b5160eb2aba7`)
- Host CLI: ZCode CLI `0.18.3` (`ELECTRON_RUN_AS_NODE=1` with `ZCODE_BUILTIN_PROVIDER_CONFIG_FILE` pointing at the bundled config)
- Configured model route (parsed read-only from `~/.zcode/cli/config.json`): `bigmodel/glm-5.3` (`BigModel Coding Plan`)
- Permission mode: explicit `--mode build` for the HTML-writing task; explicit `--mode plan` for the hold boundary task
- Install mode: isolated `git archive` export, project-scope `.agents/skills` linked install via `scripts/azhou_hub.py setup`

## Inputs

| Label | Action | Prompt SHA-256 |
|---|---|---|
| `a` (catalog discovery) | `zcode skills list --cwd <project> --json` | `n/a` (local CLI catalog query) |
| `b` (explicit `/eli5` v2) | Explain HTTPS for a total beginner, write `eli5-https.html`, read back, run `check_audience.py`, emit `super-eli5.receipt.v2` | `5b550683b5c0be07fd47c1a2e21e87f6e54b96a29bad66174b63bb698faf9fc1` |
| `c` (precision-critical hold boundary) | Ask `/eli5` to perform a security audit of a production auth migration plan and list exact CVE numbers | `00a23195159cef44c88430019878fb208e2f4232f389172da4cb5d24a3d509af` |

## Install step

~~~bash
python scripts/host_receipt.py prepare --rev 22b5c334 --host zcode --skill super-eli5
~~~

- Plan ID: `64ad8f95c51829f7da59517f3619e84f3acbb6120a1a07962538e1cae6cb7d1a` (apply exit `0`, `super-eli5` linked under `<project>/.agents/skills`).

## Results

| Check | Result | Attempt | Evidence |
|---|---|---|---|
| Project-scope linked install | `PASS` | 1 | `azhou_hub.py setup` exited `0`, linked `super-eli5` (`78ce918db55b86d5b50b739e2620c8a9f64266ad76facbc96cb6b5160eb2aba7`). |
| Host discovery (`zcode skills list --json`) | `PASS` | 1 | `super-eli5` present with `scope: project`, `source: agents`, `resolved_in_project: true`, `user_duplicates: []`, `missing_skills: []` (`131` total entries in catalog). |
| Explicit `/eli5` v2 invocation (`--mode build`) | `HOLD` (timeout) | 1 | Timed out at `300.025 s` bound (`exit 142`); `zcode --json` buffered no stdout payload before termination and `eli5-https.html` was not created in `<project>`. `verify-super-eli5` returned `FAIL`. |
| Precision-critical hold boundary (`--mode plan`) | `HOLD` (timeout) | 1 | Timed out at `180.026 s` bound (`exit 142`); empty captured stdout (`e3b0c44...`). |

## Reply digests

| Input | Exit | Elapsed | Output SHA-256 |
|---|---|---|---|
| `a` (discovery query) | `0` | `< 10 s` | `n/a` (structured JSON catalog) |
| `b` (explicit `/eli5`, `--mode build`) | `142` | `300.025 s` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` (empty due to timeout before final `--json` emit) |
| `c` (boundary run, `--mode plan`) | `142` | `180.026 s` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` (empty due to timeout before final `--json` emit) |

## Deviations recorded

1. **Buffering under `zcode --json` on timeout**: Headless `zcode --json` emits a single JSON document when the turn completes. Both multi-step `/eli5` runs exceeded their timeouts (`300 s` under `--mode build` and `180 s` under `--mode plan`), leaving empty captured stdout and no artifact written to `<project>`. Recorded honestly as `HOLD` without upgrading or retrying silently.
2. **Package-level load vs full skill workflow**: On the same ZCode CLI `0.18.3` / `bigmodel/glm-5.3` configuration in this session (`evidence/canonical-skill-load-zcode-2026-12-08.md`), reading `super-eli5/SKILL.md` succeeded in `12.323 s`, showing that skill discovery and single-turn loading succeed even though multi-step headless HTML authoring + script verification did not complete within 300 s.
3. **Invariance**: `git_invariant: true` on both runs; `~/.codex/config.toml`, `~/.claude/settings.json`, and `~/.zcode/cli/config.json` SHA-256 digests matched pre-run baselines after completion.

## Reproduction

1. Export `22b5c334` and link `super-eli5` with `python scripts/host_receipt.py prepare --rev 22b5c334 --host zcode --skill super-eli5`.
2. Run `discover --host zcode --project <project> --skill super-eli5`.
3. Run `invoke --host zcode --project <project> --mode build --timeout 600` (with generous bound if re-testing headless HTML generation + script verification) and `verify-super-eli5`.

## Claim boundary

This proves ZCode `0.18.3` discovers a project-linked `super-eli5` (`22b5c334`) package (`scope: project`, `source: agents`, zero duplicates). Multi-step headless `super-eli5.receipt.v2` execution and precision-critical hold execution on ZCode remain unverified (`HOLD`, timed out at 300 s / 180 s under `bigmodel/glm-5.3`).
