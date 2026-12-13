# Foundation CLI

`scripts/azhou_hub.py` is the repository-level, harness-neutral control surface for local information, diagnostics, explicit skill setup, opt-in checkout lifecycle operations and verification. It uses only Python 3.11+ standard library modules.

The separate `integrations` command exposes exactly two optional external integrations. Its [contract](integrations.md) distinguishes fixed source snapshots and native installation ownership from the Skill setup and receipt commands below. Installing Skills never enables these integrations. `info` adds an `optional_integrations` list and `integration_entry`; the five existing `primary_commands` and their v1 alias remain unchanged.

## Agent Skill UX layer

Four independently installable, open-format adapter packages expose this control surface without duplicating its implementation. Independent installation makes each `SKILL.md` discoverable on its own; it does not bundle a standalone copy of the repository CLI:

- [`super-azhou-info`](../skills/super-azhou-info/SKILL.md) selects the read-only `info` or `version` contract.
- [`super-azhou-doctor`](../skills/super-azhou-doctor/SKILL.md) builds a diagnostic request and never auto-fixes it. Its optional Treehouse probe reads a recorded lease and Git registration without repairing pool state.
- [`super-azhou-setup`](../skills/super-azhou-setup/SKILL.md) requires a dry-run before any explicitly authorized setup or receipt-owned lifecycle mutation.
- [`super-azhou-verify`](../skills/super-azhou-verify/SKILL.md) invokes the one authoritative full-repository gate.

The same `SKILL.md` packages can be installed into any Agent Skills-compatible root. Discovery paths and explicit invocation syntax remain host concerns, but no host receives a separate implementation. These Skills require an explicit Azhou AI Hub checkout because the CLI and source packages remain repository-level authorities; they do not scan home directories, infer a harness root, or bundle a second copy of the lifecycle code.

## Commands

~~~bash
python scripts/azhou_hub.py info --json
python scripts/azhou_hub.py version --json
python scripts/azhou_hub.py doctor --json
python scripts/azhou_hub.py verify
~~~

- `info` reports the checked-out repository, Git revision when available, Python runtime, canonical skill list, support-matrix path and verification command. The `azhou-ai-hub.info.v1` schema adds `primary_commands` as the preferred five-command field while retaining the original `commands` field with the same value; changing the schema discriminator requires an explicitly approved incompatible migration.
- `version` reports only the provable Git revision and dirty state. It does not invent installed or released version metadata.
- `doctor` checks repository shape, Python, Git metadata, canonical package presence, and optional install-target package integrity without automatically repairing them. The optional Treehouse probe reads a recorded lease and Git registration without repairing pool state; see [Treehouse diagnostics](#treehouse-diagnostics). Doctor does not claim that package-specific runtimes, host activation, Node, Chromium, hooks, or harness tools are ready. With `--verify`, it runs the public deterministic repository gate. The verification subprocess has a 600-second deadline. Doctor retains the last 8 KiB of combined output and reports the last nonempty line when available. On timeout, it fails the check and stops the verifier. On POSIX it signals the verifier's process group. On Windows it stops the direct verifier process and reports that the state of its descendants is unverified.
- `verify` delegates to `python scripts/verify.py` and preserves its exit code. The default mode is reproducible from a clean public checkout: it checks repository policy, unit tests, checked-in benchmark integrity, and Git whitespace without private evidence. `scripts/verify.py --print-summary` includes `skipped_tests` and per-gate `skipped` counts, and emits a `NOTE:` line before the final `verification passed` verdict whenever tests are skipped. The source comment gate uses the pinned development dependency in the [contributor setup](../CONTRIBUTING.md#start).
- `install` previews project component plans and applies them after confirmation. The default [Codex route](installation.md#install-hub-components-in-codex) can include native pstack. The experimental [Antigravity Desktop route](installation.md#try-antigravity-desktop) copies selected Hub Skills and Agent Rules Books; it rejects pstack and Codex-only options.

### Codex Skill discovery

Use `doctor --codex-project <absolute-project-path> --skill <canonical-name>` to query Codex's live Skill catalog. The installed `codex` CLI must support App Server `skills/list`. Run the check from the environment and profile used for the project. Codex can also use `--harness-project codex <absolute-project-path>`; the existing Codex flag still works.

When requested, JSON includes a `codex_discovery` object with the project path, `catalog_read`, `catalog_complete`, and matching entries with their names, paths, scopes, and enabled states. A missing or disabled Skill fails its check. Multiple enabled entries returned by Codex produce a warning. A missing CLI or timeout has a separate failure. When Codex reports catalog errors, Doctor retains the entries Codex returned and marks absent entries as unverified. Discovery does not start a model turn or establish invocation in an existing chat. The independent `--target` check can still verify installed bytes.

### Pi project Skill discovery

On macOS with Pi 1.10.0, run this from a terminal where `pi` is available:

~~~sh
python scripts/azhou_hub.py doctor --harness-project pi <absolute-project-path> --trust-harness-project --skill <canonical-name>
~~~

Opt in only for a project you trust. Doctor starts an offline catalog probe with a temporary Pi profile. It does not start a model turn, check user-level Skills, or change the project's trust settings. JSON includes `pi_discovery` with matching project paths. Pi exposes active commands, not a complete loader-error catalog; an absent result does not prove the Skill is not installed. Run `doctor --target` separately to check installed files.

### DeepSeek Harness Web project Skill discovery

On macOS with the official DSH CLI `0.2.2-rc.5` already available as `dsh`, use a project copy. From a Hub checkout, set the project root and preview the install:

~~~sh
PROJECT=/absolute/path/to/your/project
SKILL=super-agent-cast
python scripts/azhou_hub.py setup --target "$PROJECT/.agents/skills" --skill "$SKILL" --managed --mode copy --json
~~~

Review the destination. If the preview plans a new install, replace `<reviewed-planId>` with its `planId`, then apply it and check the native catalog:

~~~sh
python scripts/azhou_hub.py setup --target "$PROJECT/.agents/skills" --skill "$SKILL" --managed --mode copy --apply --plan-id '<reviewed-planId>'
python scripts/azhou_hub.py doctor --target "$PROJECT/.agents/skills" --harness-project dsh "$PROJECT" --trust-harness-project --skill "$SKILL"
~~~

If Setup reports an existing unowned copy or link, do not replace it. Inspect it with the original installation tool.

Opt in only for a project you trust, using its root directory. This is a preview for the pinned release candidate. Doctor starts its own temporary, authenticated Web runtime on the loopback address; it does not open a browser, prompt a model, or read your daily DSH profile. The blank session and runtime data stay in a temporary directory. The probe checks the CLI version, uses a startup timeout and socket inactivity timeouts, then stops its subprocess group.

JSON includes `dsh_discovery` with the actual project `SKILL.md` paths selected by the native catalog. Doctor checks project copies under `.agents/skills/` and `.dsh/skills/`. DSH resolves linked Skill paths: if the resolved path is outside the project, Doctor reports that it could not prove project scope. This does not mean the Skill is missing. To check the installed bytes and receipt, pass `--target <absolute-skill-root>` separately. If both project roots hold a same-named copy, use the reported winning path to identify which copy the host exposes.

### Experimental change scope

For planning or review with an explicit baseline, inspect the four Git layers:

~~~bash
python scripts/azhou_hub.py scope --project /absolute/path/to/worktree --base <base-commit> --head <head-commit>
~~~

The `azhou-ai-hub.change-scope.v1` result separates commits since the unique merge base, staged changes, unstaged changes and non-ignored untracked files. It includes resolved commits, the raw index and index-entry hashes, effective tracked attributes, selected Git settings and hashes of affected worktree bytes. Paths are leads for impact analysis, not a semantic consumer graph. Git failures, ambiguous refs and unsupported index or configuration states return an error. Replacement refs, clean filters, submodules, split indexes, intent-to-add and hidden index flags are currently unsupported.

This observation is not an atomic snapshot or a lock. Ignore rules and all possible Git inputs are not bound by its identity; ignored files are excluded. Before using a result to bind a review or execution, rerun the full command and compare the complete output, and stop if the project can change concurrently. A repeated result cannot rule out a change immediately afterward. The temporary directory must be outside Git worktrees and Git directories; the command does not fetch, stash or change the target index.

### Record semantic impact

When interfaces, state, receipts, generation, installation or verification entry points change, attach an impact record to the task evidence. Start from affected consumers and trace back to the actual entry, defaults, rejection point and commit point. Identify authoritative and derived state, compatibility aliases, dynamic routing, isolation boundaries, and the source-to-generated-to-installed chain where applicable. Record the owner, required scenarios and gates for each affected surface, and disclose unresolved consumers instead of assuming the path list is complete. Reuse current machine-readable registries as the authority for their sets.

- After making the change, search affected current docs, user-facing copy and generated outputs for the previous names, counts, URLs and claims. Correct any wording that no longer holds.
- When a user or reviewer points out an omission, trace its cause and check related entry points, variants and consumers for the same omission. Fix affected cases within the authorized scope.

### Treehouse diagnostics

When a task is running inside a Treehouse pool, doctor can inspect the recorded lease within an explicit boundary without asking Treehouse to heal pool state. Direct Treehouse commands have their own effects; see the [worktree policy](worktree-policy.md#boundary).

~~~bash
python scripts/azhou_hub.py doctor \
  --treehouse-root /absolute/path/to/treehouse-pool \
  --json
~~~

This check requires Treehouse 2.3.0 or newer and calls only `treehouse --version`. It checks the boundary first, then reads one existing `treehouse-state.json` on the checkout's ancestor path and verifies the recorded lease id, holder, and reciprocal Git worktree registration. For state version 4, it also verifies Treehouse's keyed seed-inventory digest; an invalid key or digest fails the check. Unversioned legacy state without seed metadata is accepted; versions 1–3 require recovery and unknown versions fail. Malformed, ambiguous, symlinked or changing evidence also fails. A pass describes a recorded snapshot; the seed digest does not authenticate the lease identity, prove an active writer lock or exclude changes immediately after inspection. Custom layouts whose state file is not on the checkout's ancestor path cannot be verified by this probe. Doctor never calls `status`, `get`, `return`, `prune` or `destroy`.

Use `--help` on the root command or any subcommand for current options.

## Setup: inspect first, apply explicitly

`setup` requires an explicit harness skill root. Its default is a dry-run; `--apply` is the mutation checkpoint.

In terminal output, the preview gives you the exact `--apply --plan-id` arguments when there are skills to install. If every selected skill is current, the preview reports that no action is needed. Scripts can use the `planId` in the JSON response.

~~~bash
SKILLS_HOME=/absolute/path/to/harness/skills

python scripts/azhou_hub.py setup \
  --skill super-repo-pedant \
  --target "$SKILLS_HOME" \
  --mode link \
  --json

python scripts/azhou_hub.py setup \
  --skill super-repo-pedant \
  --target "$SKILLS_HOME" \
  --mode link \
  --apply --plan-id '<reviewed-planId>' \
  --json

python scripts/azhou_hub.py doctor \
  --skill super-repo-pedant \
  --target "$SKILLS_HOME" \
  --json
~~~

Use `link` for checked-out contributor work and `copy` for an isolated package snapshot. Omit `--skill` to plan all canonical packages. Repeating the same setup converges to `current`. If a destination contains a different symlink, file or directory, setup returns `conflict` and does not overwrite it.

A destination symlink that already resolves to identical canonical package content from another checkout of this repository reports `conflict-same-source` instead of `conflict`: the destination is not foreign, it is the same package linked by a different checkout. A dry-run in that state still emits its `planId`, reports `dry_run_same_source`, and exits `3` so acceptance pipelines can distinguish it from a real failure; `--apply` keeps refusing until the duplicate checkout is resolved or a different target is chosen.

The normal JSON setup result names the source, destination, mode, applied state and per-skill outcome. It is emitted to stdout and does not establish durable ownership.

## Managed checkout lifecycle: explicit opt-in

Use managed mode only when this CLI should later repair, switch or remove the exact artifact it installed. Managed mode accepts one skill. The preview shows the receipt path under the chosen target. The default is `TARGET/.azhou/hub/receipts/SKILL.json` (with `.azhou/hub/receipts/` created using private `0700` directory permissions and `0600` receipt files). Use `--receipt` to choose a different name in that directory.

~~~bash
python scripts/azhou_hub.py setup \
  --managed \
  --skill super-repo-pedant \
  --target "$SKILLS_HOME" \
  --mode link \
  --json

python scripts/azhou_hub.py setup \
  --managed \
  --skill super-repo-pedant \
  --target "$SKILLS_HOME" \
  --mode link \
  --apply \
  --plan-id '<reviewed-planId>' \
  --json
~~~

The v2 receipt records the canonical source, source digest, explicit target, recomputed destination, repository revision, and the installed filesystem object's device, inode, and mode. Package digests include file bytes plus the normalized executable bit. Its integrity digest detects accidental corruption; it is not a signature and does not authenticate an untrusted file. Every later mutation also requires `--target` and independently revalidates the current canonical skill, source digest, destination boundary, executable intent, and installed object identity.

Receipts from the prior metadata root are compatibility sources only. Move validated receipts into the hub namespace with a reviewed plan id:

~~~bash
python scripts/azhou_hub.py migrate-receipts --target "$SKILLS_HOME" --json
python scripts/azhou_hub.py migrate-receipts \
  --target "$SKILLS_HOME" --apply --plan-id '<reviewed-planId>' --json
~~~

Migration preserves the source directory and rejects receipt drift, target mismatch, source mismatch, forged identity, symlinks and changed plans. Lifecycle commands never fall back to the prior root.

Legacy `azhou-ai-hub.install-receipt.v1` files remain readable but cannot authorize migration or deletion because they did not record an object identity. Run `repair` without `--apply` to inspect the upgrade, then explicitly run `repair --apply`. The upgrade validates source and installed content with the original v1 byte digest, records the current object identity, and recomputes both executable-aware v2 digests before writing the receipt. Byte drift remains a conflict; v1 could not prove historical executable intent beyond the current canonical source.

Set `RECEIPT` to the exact path shown in the setup preview or apply result before running a lifecycle command.

~~~bash
# Restore only a missing, receipt-owned artifact.
python scripts/azhou_hub.py repair \
  --receipt "$RECEIPT" --target "$SKILLS_HOME" --json
python scripts/azhou_hub.py repair \
  --receipt "$RECEIPT" --target "$SKILLS_HOME" --apply --json

# Switch the same skill at the same target between link and copy.
python scripts/azhou_hub.py migrate \
  --receipt "$RECEIPT" --target "$SKILLS_HOME" --mode copy --json
python scripts/azhou_hub.py migrate \
  --receipt "$RECEIPT" --target "$SKILLS_HOME" --mode copy --apply --json

# Remove only the exact artifact still matching the receipt.
python scripts/azhou_hub.py uninstall \
  --receipt "$RECEIPT" --target "$SKILLS_HOME" --json
python scripts/azhou_hub.py uninstall \
  --receipt "$RECEIPT" --target "$SKILLS_HOME" --apply --json
~~~

`repair` never updates changed source or overwrites drift. `migrate` does not move between harness roots or rename a skill. `uninstall` does not scan by name, accept `--force`, or remove drifted/unowned content. When the skill files are already absent, the preview says whether the uninstall still needs to be recorded. To reinstall after a recorded uninstall, archive the old receipt outside the active receipts directory, then create a new managed setup plan. A successful removal retains the unchanged, integrity-checked v2 receipt and creates a hard-linked uninstall record in `.azhou/hub/uninstalled/`. The record is bound to the receipt's name, file identity and digest; Doctor checks those, the same source and an absent destination. Existing v2 receipts containing `lifecycle_state: uninstalled` remain supported. The target filesystem must support hard links. An unexpectedly missing active installation remains a failure. To reconcile an older retained v2 receipt after an intentional uninstall, run uninstall without `--apply`, inspect the already-absent result, and rerun with `--apply`. If recording the completed removal fails, uninstall reports partial. When the old active receipt remains in place, Doctor reports it as inconsistent. If another actor moved it, Doctor cannot infer that history from an empty receipt directory. An uninstalled receipt cannot authorize repair or migration. Uninstall records retain a link to the original receipt even after its active path is archived.

On POSIX systems, record creation uses directory-relative operations and rejects symbolic links. Windows holds path components open without delete sharing through record creation and the first verification. This blocks renaming or replacing those components while the handles are held. The final check runs after the handles are released. A conflicting Windows handle can prevent this guard from opening; if the artifact was already removed, uninstall reports partial. Other platforms without either mechanism refuse the uninstall before removal. No mechanism replaces an existing receipt or record. A POSIX directory can still be moved by an uncooperative process while its handle is open; the record may then remain in the moved directory, and a persistent path change is reported as partial. These checks do not coordinate with processes that ignore the mutation lock.

If record publication fails after the relevant handles have been acquired, or final verification fails, the partial result includes a `recovery` object on POSIX and Windows. It reports the receipt, expected directory, record name, and available identities. Windows captures its directory identity while the directory is pinned and includes the observed path only when the path still identifies that directory. macOS and Linux use the open directory descriptor to verify the observed path. When a path cannot be confirmed, the observed directory is `null`. On Windows, an unverified directory path leaves the record state `unknown`. Failures before record publication can provide the manual-review warning alone.

These observations can become stale. A present record may have been created or replaced by another process. Stop concurrent changes, recheck the receipt and record without following links, and inspect ownership before deciding whether and how to restore or archive them. Do not automatically delete the record or repeat uninstall. The same observations and warning appear in text output.

## Exit codes and status

| Result | Exit code |
|---|---:|
| Healthy doctor, including warnings | `0` |
| Setup or lifecycle dry-run; successful apply; already current/absent | `0` |
| Setup dry-run blocked only by `conflict-same-source` (`dry_run_same_source`) | `3` |
| Failed doctor; conflict, invalid receipt, rollback failure or other mutation error | `1` |
| Invalid command or option | `2` |
| `verify` failure | underlying verifier exit code |

Doctor checks use `pass`, `warn`, `fail` and `skip`. Warnings produce `degraded` health but do not masquerade as a failed deterministic gate.

## Ownership boundary

The Skill foundation commands documented on this page do not contact registries, self-update, rewrite harness configuration, install hooks, clean caches or infer a harness home. Their lifecycle commands own only artifacts created by explicit managed checkout setup and proven by a valid receipt plus current filesystem identity. Package-manager installations still use their package manager for update and removal. Skill-specific lifecycle adapters remain explicit and keep their own setup/uninstall contracts.

The design source and portability decisions are recorded in [the oh-my-claudecode foundation research](research/oh-my-claudecode-foundation-capabilities.md) and [the Azhou Skill portability follow-up](research/azhou-skill-portability.md).
