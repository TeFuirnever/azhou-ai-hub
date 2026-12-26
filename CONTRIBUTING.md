# Contributing

Contributions start with a real task or observed failure and end with reproducible evidence. The [Azhou Skill Standard](docs/skill-standard.md) governs every skill package.

中文贡献者可以直接用中文提交 issue 和 PR；机器字段、canonical skill name 和 commit title 保持英文。

## Start

1. Search [issues](https://github.com/TeFuirnever/azhou-ai-hub/issues) and [discussions](https://github.com/TeFuirnever/azhou-ai-hub/discussions).
2. Fork the repository and branch from <code>main</code>.
3. Keep one pull request focused on one falsifiable behavior or repository outcome.
4. Run the repository gate before opening the PR. From the checkout root, create a virtual environment with Python 3.11 or newer and activate it.

~~~bash
python3 -m venv .venv
source .venv/bin/activate
~~~

On Windows, use `py -3 -m venv .venv` and activate it with `.\.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/Scripts/activate` in Git Bash. Reuse the environment if you already created it with a supported Python version.

In the activated environment, use the same Python interpreter to install the pinned comment lexer and run the gate.

~~~bash
python -m pip install --require-hashes --only-binary=:all: -r .github/requirements/comment-lint.txt
python scripts/verify.py
~~~

Excalidraw render/export work also follows its [locked dependency setup](skills/super-excalidraw-diagram/references/setup.md).

Maintainer and coding-agent workflows that need parallel local checkouts follow the [Treehouse worktree policy](docs/worktree-policy.md). Ordinary contributors can continue to use a normal fork and focused task branch.

The repository gate bans new comments across Hub-maintained source. Record design rationale in an ADR. See the [comment ratchet decision](docs/decisions/source-comment-ratchet.md).

### Component tests

The Python repository gate includes root unit tests, package validation and registered benchmark checks. Run the applicable component suite as well; these suites have separate jobs in [CI](.github/workflows/ci.yml).

| Component | Working directory | Commands |
| --- | --- | --- |
| Website templates, build output and browser interactions | `site/` | `npm ci`, `npm test`, `npm run build`, `npm run test:build`, then `npm run test:browser` |
| Source Library collection and publication | `packages/source-library/` | `uv run --locked python -m unittest -v test_library` |
| Workbench shared build and native adapters | `packages/azhou-agent-inspector/` | [Build check, package tests, and browser smoke commands](packages/azhou-agent-inspector/README.md) |

The repository gate discovers root tests under `tests/`, including real CLI migration recovery. Website unit and DOM tests under `site/test/` run with `npm test` before a build. After building, `test:build` checks the published RSS, article and asset routes over loopback HTTP, using Python 3.11+ for strict XML parsing. It also checks that damaged output fails the gate. `test:browser` exercises the built website in a fresh headless Chrome/Chromium profile; set `CHROME_BIN` when the executable is not on the standard path.

Both CI and Pages run the build-output and browser checks before accepting the site artifact. Browser bridge checks and pstack generation/native gates retain their component-specific setup in the CI workflow. Browser smoke checks cover their stated interactions; visual approval and live-host integration still require their applicable experience review.

## Local tools and production files

The Hub checkout carries no project-level Skills. Agent Rules Books ship separately from `packages/agent-rules-books/skills/`. Production files such as `hypit.runtime.json`, `.hypit/` and `productions/` are Git-ignored. Preserve existing local files when running repository verification. See the [package boundary](docs/skill-standard.md#2-包结构与运行边界).

## Choose the change type

### Add a skill

- Place one independently installable package at <code>skills/&lt;canonical-name&gt;/</code>.
- Include progressive references, reproducible setup for external dependencies and provenance for adapted/vendored material.
- Keep prompts, expected outputs, fixtures and judge records in <code>benchmarks/&lt;canonical-name&gt;/</code>.
- Add deterministic package tests plus at least one bounded real-task evaluation contract.
- Add the skill to both READMEs and the support matrix without claiming unverified harness parity.

### Fix a skill

- Point to a reproducible failure or safety risk.
- Add or identify a regression before changing the instruction or script.
- Change the smallest mechanism that explains the failure.
- Run the affected real-task comparison with frozen prompt, runtime tree, time limit and permissions.
- Never let history collectors, hooks or background judges modify the live package.

### Add benchmark evidence

- Use attempt 1 and an immutable case/runtime digest.
- Separate operational, semantic, deterministic and human/visual gates.
- Identify human reviewers; <code>skipped</code> is never <code>passed</code>.
- Commit only synthetic/redacted fixtures, aggregate receipts and mechanism-level conclusions.
- Keep raw conversations, private paths, identities, tokens and unpublished assets outside Git.

### Add host discovery and invocation receipts

Use `scripts/host_receipt.py` on a clean commit exported via `git archive` outside the repository working tree:

1. **Install**: Run dry-run and `--apply` setup (`--mode link`, `.agents/skills` for Codex and ZCode), recording the `planId`, package `SKILL.md` SHA-256, and installer `source_digest`.
2. **Discovery**: Record host-native skill discovery separately from any user-scope duplicate copies under the operator's personal skill roots; report `names_only` when a host does not expose resolved paths.
3. **Explicit invocation**: Run one bounded headless call per case (`--ephemeral` for Codex, explicit `--mode` instead of implicit `yolo` for ZCode), counting attempts from `1` and keeping raw transcripts/summaries out of Git under `--evidence-root`.
4. **Boundary and independent verification**: Exercise hold or fail-closed boundaries and re-run package validators (for `super-eli5` v2, independently run `check_audience.py` in addition to inspecting the model receipt). Record `skipped`, timeouts, or failed assertions honestly as hold/not-replayed rather than passing.
5. **Redaction and invariance**: Confirm before-and-after SHA-256 parity of host global config files, clean git status invariance, and zero leaked home paths, temp paths, tokens, or raw conversations via `python scripts/host_receipt.py check-redaction`.

### Change the project standard

- Explain the cross-skill failure the rule prevents.
- Update [docs/skill-standard.md](docs/skill-standard.md) once; do not copy a competing authority into every skill.
- Update all materially conflicting packages, tests and docs in the same PR.
- Treat permission, deletion, privacy and publication boundaries as safety changes.

## Commit contract

Use Conventional Commit style:

~~~text
feat(super-repo-pedant): add memory inventory proof
fix(excalidraw): preserve editable arrow bindings
docs(readme): clarify one-path installation
test(super-repo-pedant): cover closeout trigger boundary
ci: pin actions and require benchmark gates
~~~

One commit answers one “why.” Implementation, its tests and necessary contract update may share a commit; unrelated skills may not. Commit bodies explain motivation, risk and evidence instead of repeating the diff.

Do not rewrite public default-branch history. Automation must not create high-frequency statistics commits.

## Pull request evidence

Complete the PR template:

- real task/failure and expected outcome;
- affected skill, schema or project contract;
- security/privacy/permission impact;
- commands and results;
- benchmark case and paired votes when behavior changed;
- documentation/provenance updates;
- limitations and rollback.

Three independent paired judges with reversed A/B order are required for skill promotion. Automated scores are triage, not promotion authority. The exact diff still needs human approval.

For a new agent-authored Azhou AI Hub PR under the approved maintainer workflow, prepare the complete editable PR body with [Super Maker’s Mark](skills/super-makers-mark/SKILL.md) before opening it. Use the existing stdout-only formatter with the verified creation origin. For example, where ChatGPT Dot actually contributed:

~~~bash
python skills/super-makers-mark/scripts/mark.py add --reviewed-markdown --hub-participated --declared-origin chatgpt-dot < draft.md > marked.md
~~~

Use only an established origin from the helper’s choices; omit `--declared-origin` if none is known and use `--hub-participated` only when Hub participation is established. The English footer describes creation, not the current host or a reviewer. Keep actual GitHub Codex review attribution in GitHub's native review record, not the creation footer; a requested review is not a completed review.

Submit the complete marked body with the ordinary authorized creation tool (for example, `gh pr create --body-file marked.md` or the connector's body field). Read the created PR back to check the footer is present once, at the end, with the reviewed content intact. If the formatter detects a conflicting or modified footer, stop the attribution change; do not overwrite credit. This is a creation-time workflow, not an automatic GitHub write hook, retroactive edit, or requirement for human or dependency-bot PRs. Other documents remain opt-in.

## License and sources

By contributing, you agree your contribution is available under the repository [MIT License](LICENSE) and that you have the right to submit it.

Adapted or vendored material must include:

- source URL;
- immutable version or commit;
- license identifier and retained notice;
- local files affected;
- reproducible update and verification path.

Publicly visible code with no license cannot be copied into this repository. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Review

Maintainers may close a proposal that cannot provide a bounded task, reproducible evidence, safe source rights or a maintainable runtime boundary. Disagreement is resolved using current code, tests, execution evidence and the project standard—not authority by assertion.
