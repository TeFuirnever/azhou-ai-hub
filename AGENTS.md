# Azhou AI Hub agent rules

## Repository shape

- Follow [product principles](docs/principles.md) and the [roadmap](docs/roadmap.md) for direction; they do not override current runtime contracts, support evidence or legal grants.
- Avoid unnecessary secondary labels and descriptions. Let the layout do the explaining.

- [`docs/skill-standard.md`](docs/skill-standard.md) is the project authority for every skill's package, setup, brand lifecycle, evidence, evaluation, evolution, and closeout.
- [`docs/integrations.md`](docs/integrations.md) governs the optional integrations under `packages/`. Maintain their canonical package sources, preserve original-import provenance, and fingerprint current `runtime_paths` inputs for each plan. Keep native installation ownership and installation/discovery/invocation evidence distinct. They do not become canonical Skills or bypass the orchestrator composition rule.
- When a contributor asks Ask Azhou to choose a skill in this checkout, use the [project router](skills/super-ask-azhou/SKILL.md).
- Keep every canonical skill independently installable under `skills/<canonical-name>/`. The Hub checkout carries no project-level Skills. Keep development-only evaluation material under repository-level `benchmarks/`.
- `README.md` is the English public entry and `README.zh-CN.md` its Chinese reader mirror. Material product, install, evidence, compatibility, security, or license changes update both in one commit.
- Public support claims must match `docs/support-matrix.md`. Portable runtime does not imply identical hooks, memory APIs, or tool access across harnesses.
- Do not add `agents/openai.yaml` or other model-specific package identity. Harness adapters must call a neutral core or stay in documented examples.
- Every canonical package carries one restrained Azhou identity anchor in its `SKILL.md`; interactive skills additionally broadcast one restrained Azhou anchor per material stage with a stable receipt. Emoji stays out of schema keys, enums, digests, paths, commands, tests, and raw evidence.
- Adapted or vendored material requires an immutable source, license, retained notice, local boundary and reproducible update path. Public code without a license is not reusable source.
- Long-range plans and ticket drafts live under `.planning/`, which is git-ignored and therefore absent from Treehouse worktrees; read them from the maintainer checkout by absolute path whenever a task references them. Maintainer-requested, reviewed design references may be promoted to tracked package `docs/design/` directories. Mark proposals and unverified behavior explicitly. Keep raw transcripts, private inventories, installation receipts and lease state in ignored local evidence.

## Conversational Style

- Keep answers short and concise
- No emojis in commits, issues, PR comments, or code
- No fluff or cheerful filler text (e.g., "Thanks @user" not "Thanks so much @user!")
- Use concise, clear, simple language. Define unavoidable jargon before using it.
- Explain non-trivial designs and problems as: problem, concrete example or short trace, then solution. State why the solution is necessary and distinguish it from optional complexity.
- Prefer concrete behavior and small illustrations over abstract summaries, dense terminology, or unexplained lists of changes.
- When the user asks a question, answer it first before making edits or running implementation commands.

## Code Quality

- Read files in full before wide-ranging changes, before editing files you have not fully inspected, and when asked to investigate or audit. Do not rely on search snippets for broad changes.
- Check external API usage against the dependency versions, host capabilities, and contracts of the affected component.
- Diagnose failing checks before changing behavior. Never remove functionality, weaken assertions, or relax verification criteria just to make a check pass.
- Edit the canonical source and regenerate derived files using the component's documented process. Review the generated diff and keep unrelated changes out of the patch.

## Dependency and Install Security

- Review dependency manifests and lockfiles together. Follow the component's version and installation policy. Inspect new or changed lifecycle scripts before running them.

## Changelog

- Add notable changes under `## [Unreleased]` in [CHANGELOG.md](CHANGELOG.md). Read the section first and reuse existing subsections. Preserve published entries unless explicitly correcting the historical record.

## Change scope

- Separate authorized change targets, mechanism references, protected objects and evaluation subjects before work; none grants authority over another. Follow [scope and attribution](docs/skill-standard.md#11-scope-and-attribution) and the [stable-source update rules](docs/skill-standard.md#12-stable-source-updates).
- **pstack is excluded from Hub Skill upgrades and autonomous evolution**, including its bundled skills. Do not enhance, upgrade, regenerate, install or reconfigure it in a Skill task, or use pstack maintenance tasks as in-scope benefit evidence. Upstream maintenance requires a separate explicit task under the existing [source and generation contract](docs/integration-provenance.md#pstack-source-and-generation-chain); preserve its pristine sources, recorded patch queue and adapters rather than asserting assembled byte parity or deleting them.
- Protect actual shared-dependency effects without expanding scope. Unattributed host/configuration drift is an observation, not automatically a task-caused defect or a global blocker. A hold must name the affected action, dependency/evidence, owner and release condition; pause the affected action when safety cannot be established and continue independent work. Never repair excluded objects or write back shared host configuration without authorization.
- Host-side operations on managed installs (plugin installs, migrations, uninstalls) close out by aligning `docs/support-matrix.md` and the provenance contract with the new reality and recording a dated receipt; the closeout pass treats support-matrix as a required review surface for such tasks.

For change planning or review with an explicit base and head, use the experimental [Foundation scope command](docs/foundations.md#experimental-change-scope) to separate committed, staged, unstaged and non-ignored untracked paths. Recheck the complete result before relying on it and stop if concurrent changes cannot be excluded. Trace owners and consumers in the [semantic impact record](docs/foundations.md#record-semantic-impact); path lists are not semantic closure or proof of an atomic snapshot.

## Git and GitHub

- Use `type(scope): imperative summary`. One commit answers one reason; code, its test and necessary contract update may stay together. Preserve frozen/reviewed candidates; governance or report corrections use a new commit. Changed content requires a fresh exact-diff binding, not reuse of an earlier approval.
- Merging to `main` is squash-only and stays blocked until the ruleset's required checks pass and every review thread (including CodeQL and bot comments) is resolved.
- Do not rewrite public default-branch history or let bots create statistics-only commits.
- GitHub Actions use least privilege, full commit-SHA action pins, bounded timeouts and no untrusted `pull_request_target` checkout.
- Keep versioned docs in the repository rather than a competing Wiki. Security reports use private advisories, never public issues.

- Never commit unless the user asks.

Committing:

- Only commit files YOU changed in THIS session.
- Stage explicit paths (`git add <path1> <path2>`); never `git add -A` / `git add .`.
- Before committing, run `git status` and verify you are only staging your files.

Never run (destroys other agents' work or bypasses checks):

- `git reset --hard`, `git checkout .`, `git clean -fd`, `git stash`, `git add -A`, `git add .`, `git commit --no-verify`.

If rebase conflicts occur:

- Resolve conflicts only in files you modified.
- If a conflict is in a file you did not modify, abort and ask the user.
- Never force push.

## Issues and PRs

When creating a new approved agent-authored Hub PR, prepare and verify its English Maker’s Mark footer as part of [Pull request evidence](CONTRIBUTING.md#pull-request-evidence). Use only established creation provenance and keep review attribution separate. Do not retroactively apply the mark to existing PR bodies or require a mark on human or dependency-bot PRs.

When reviewing PRs:

- Do not run `gh pr checkout`, `git switch`, or otherwise move the worktree to the PR branch unless the user explicitly asks.
- Use `gh pr view`, `gh pr diff`, `gh api`, and local `git show`/`git diff` against fetched refs to inspect PR metadata, commits, and patches without changing branches.
- If you need PR file contents, fetch/read them into temporary files or use `git show <ref>:<path>` without switching branches.

When posting issue/PR comments:

- Keep comments concise, technical, in the user's tone.

## Treehouse worktrees

- Treehouse `v2.3.0` or newer is the default for temporary, concurrent, experimental and coding-agent implementation work in maintainer checkouts. Acquire a durable lease with `treehouse get --lease --json --lease-holder <task-id>`.
- Record the returned path, lease ID and holder in task evidence. Use one task, one lease and one `codex/<task>` branch; verify the leased path belongs to this repository before writing. One active writer owns a worktree; a lease is not a writer lock. Resume only after identifying or handing off that owner; reviewers use read-only snapshots.
- Direct `git worktree add` is reserved for an explicitly approved, long-lived manual worktree. If Treehouse is unavailable, do not install or upgrade it implicitly; report the blocker or obtain approval for the fallback.
- Never return a dirty, unmerged, unverified or in-use worktree. Never prune or destroy dirty, unlanded, in-use or leased work. Keep the lease until work is landed or preserved by a separately verified recovery point.
- Before returning a lease, `cd` the host shell out of the worktree and have persistent agent shells do the same; a shell left inside the deleted directory fails `getcwd` afterward.
- Automated return requires both `--if-lease-id` and `--if-lease-holder`. Do not use path-only automation or `treehouse return --force`.
- Destructive Treehouse operations stay dry-run-first. `--include-unlanded`, `--include-in-use` and `--include-leased` require explicit user authorization for the exact path.
- Treehouse provides workspace and lifecycle isolation, not a security sandbox, identity proof or approval boundary. Follow [`docs/worktree-policy.md`](docs/worktree-policy.md) for acquisition, migration, recovery and closeout.

## Super Repo Pedant invariants

- Treat code and machine-readable configuration as current behavior. Keep unimplemented spec intent in reminders.
- Preserve every `neat-freak` capability unless `skills/super-repo-pedant/references/neat-freak-compatibility.md` records a tested safety conflict or implementation disadvantage.
- Never let lifecycle hooks or history observers mutate the live skill. Evolution candidates require deterministic checks, paired majority, no safety regression, and exact-diff human approval bound to actual patch/source/result bytes; see [the evolution contract](skills/super-repo-pedant/references/evolution-contract.md). Declare integrity repair, task-quality gain and recursive improvement separately; a receipt or vote alone is not effect evidence.
- Keep raw agent history, excerpts, local inventory, hook state, and evolution candidates out of Git.

## Verification

- If you create or modify a test file, run it and iterate on test or implementation until it passes.
- Run the applicable [component tests](CONTRIBUTING.md#component-tests) in addition to the repository gate. Follow the affected package's setup and verification instructions.
- Use fixtures, temporary environments, or simulated adapters to keep automated tests isolated from live providers, paid APIs, personal credentials, and shared host configuration. Verify live hosts separately and record what you actually exercised.
- For a reported regression, add a test that reproduces the failure before the fix and passes afterward. Reference the originating issue when one exists.

Before merging or releasing a user-visible website, Skill, or CLI change to functionality, copy, or interaction, complete the [pre-release experience review](docs/principles.md#%E4%B8%8A%E7%BA%BF%E5%89%8D%E4%BD%93%E9%AA%8C%E5%A4%8D%E6%A0%B8) and record evidence for the final candidate.

Freeze writes during version-bound verification: capture HEAD, index, complete changed-file bytes, runtime and evaluator/input identities before and after. A concurrent edit, commit or rebase invalidates that version-bound verdict even if the command exits zero; preserve it and rerun on a stable isolated revision. Do not rerun an evaluator in its frozen evidence directory. See [worktree verification](docs/worktree-policy.md#single-writer-and-verification-freeze) and [evaluation rules](docs/skill-standard.md#41-evaluation-integrity).

Complete the [contributor verification setup](CONTRIBUTING.md#start). Before handoff, run the gate from the checkout root with that same Python environment.

```bash
python scripts/verify.py
```

This runs repository policy, the [source comment ratchet](docs/decisions/source-comment-ratchet.md), the retired-surface reverse scan, Hub unit tests, package manifest/lifecycle suites, every registered benchmark-integrity suite, and working/staged Git whitespace checks. For Excalidraw runtime changes, also execute the render/export/visual gates in `skills/super-excalidraw-diagram/references/setup.md`.

Use `uv run --with pyyaml python <skill-creator>/scripts/quick_validate.py skills/<skill>` only for development validation; PyYAML is not a runtime dependency of these skills.
