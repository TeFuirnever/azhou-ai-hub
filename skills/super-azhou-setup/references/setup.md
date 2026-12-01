# Azhou Setup setup and compatibility

## Requirements

- An Azhou AI Hub checkout containing `scripts/azhou_hub.py`, `docs/skill-standard.md`, and the source skill packages.
- Python 3.11 or newer.
- An explicit writable Agent Skills root supplied by the user or calling environment.

This Skill is harness-neutral and does not bundle the repository-level Foundation CLI or infer host installation paths. The maintained hosts are Codex, Claude Code and ZCode; Antigravity Desktop has an experimental project route. Discovery and permissions must be checked in the active host.

## Dry-run and apply

~~~bash
python scripts/azhou_hub.py setup --skill <name> --target <absolute-root> --mode link --json
python scripts/azhou_hub.py setup --skill <name> --target <absolute-root> --mode link --apply --plan-id <reviewed-planId> --json
~~~

Managed operations use a receipt directly below `<target>/.azhou/hub/receipts/`. Run every `repair`, `migrate`, or `uninstall` command once without `--apply`, review the exact plan, then apply only with authorization.

Setup distinguishes two destination conflicts. A `conflict` row is foreign content: an unowned directory, a file, or a symlink resolving to different package content; it fails with exit code `1`. A `conflict-same-source` row means the destination symlink already resolves to canonical package content identical to this checkout, typically a link owned by another checkout of the same repository. A dry-run blocked only by `conflict-same-source` reports `dry_run_same_source` and exits `3` while still emitting the `planId`; `--apply` keeps refusing until the duplicate checkout is resolved or a different target is chosen.

Receipts under the prior metadata root are not read as a fallback. Use `migrate-receipts --target <absolute-root> --json`, review the emitted `planId`, then rerun with `--apply --plan-id <reviewed-planId>`. The source remains intact.

Current managed installs write `azhou-ai-hub.install-receipt.v2`, including the installed object's filesystem identity and executable-aware package digest. Legacy v1 receipts cannot authorize migration or deletion; an explicit `repair --apply` validates their original byte digests, records the current object identity, and recomputes source and installed v2 digests. Byte drift remains blocked.

Package-manager installations stay owned by their package manager. This Skill cannot adopt or remove them.

## Skills CLI installation

Use the project directory as the working directory for a project-scoped install. Add `--global` when the user chooses user scope. Confirm the chosen scope and the Skill name before an operation.

~~~bash
npx skills add https://tefuirnever.github.io/azhou-ai-hub/downloads/super-ask-azhou.tgz --agent codex
~~~

Follow the Hub [upgrade and uninstall guide](https://github.com/TeFuirnever/azhou-ai-hub/blob/main/docs/installation.md#upgrade-or-uninstall) for the installed skill and scope. Inspect the installed files before updating a user-wide copy. Skills CLI 1.9.1 can report that it is up to date even when those files have local edits. Before removing a shared copy, check which hosts use it. Verify the path after removal.

## Managed update

The receipt records the source path and digest as well as the installed artifact identity. A changed source is a conflict for repair and uninstall. Before changing the source checkout, use the existing source to inspect the receipt and preview `uninstall`. After an explicitly authorized uninstall succeeds, move the old receipt out of the active receipt directory. Preserve the original source revision and archived receipt. Update the source checkout, run managed `setup` against the same target with a fresh plan, and verify the new bytes with `doctor`. Restore the old revision through the same receipt-owned sequence if rollback is needed. An absent old source or changed installed artifact requires recovery of the exact source or user-owned changes before proceeding.

If uninstall reports `partial`, stop concurrent changes and show any `recovery` fields. The observed path and identities may have changed again. Inspect the receipt and record manually without following links; do not automatically delete the record or repeat the uninstall.

## Project-copy update

Use this experimental route only for an explicitly selected project copy installed by the Hub component installer, not a package-manager installation or a receipt-managed copy. Resolve the Hub checkout, the absolute project workspace, one catalog (`hub-skills` or `agent-rules-books`), one package name, and an existing private backup directory inside the project but outside `.agents`. The directory must be owned by the current user with no group or other POSIX permissions; ACLs can grant additional access. Any entries in the current or legacy checkout-managed receipt directories block this route, even for another Skill. Inspect ownership; do not automatically migrate or delete receipts. Stop active agents and other project writers. The host must allow access to both checkout and project.

From the same working directory, preview with the chosen values:

~~~bash
python scripts/azhou_hub.py preview-copy-update --catalog <catalog> --name <name> \
  --workspace <absolute-project> --backup-dir <absolute-private-backup-directory> --json
~~~

Review the source, installed path, backup path and `planId`. Add `--include-inventory` to the JSON preview to review paths, identities and hashes; the inventory may expose private filenames and can be large. Review local changes with the user before applying. The backup retains the entire old directory, but local changes are not merged into the new copy. The operation creates no managed receipt and does not adopt the copy.

After the user authorizes the exact plan and target, use the same checkout, working directory and selection:

~~~bash
python scripts/azhou_hub.py update-project-copy --catalog <catalog> --name <name> \
  --workspace <absolute-project> --backup-dir <absolute-private-backup-directory> \
  --plan-id <reviewed-planId> --apply --json
~~~

Report the returned installed path, backup and recovery record. If the result is `partial` or execution stops unexpectedly, stop concurrent changes and inspect the reported expected paths, identities, recovery record and lock before deciding how to recover. Paths may have moved and the record may be incomplete; do not automatically delete or retry. Atomic exclusive descriptor-relative rename and a same-filesystem backup are required. This route has not been validated end to end in Antigravity Desktop.
