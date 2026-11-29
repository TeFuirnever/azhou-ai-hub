# HUB-MAINT-002 — Preserve Foundation CLI and migration boundaries

**Status** Recorded 2026-11-29

These decisions preserve the behavior shipped by the [Foundation CLI](../foundations.md).

- Keep the five portable commands in `primary_commands` and keep receipt-owned lifecycle verbs in their separate contract. Preserve `commands` as the v1 alias until an approved schema migration can account for its consumers.
- The host doctor’s rename map represents canonical names with known legacy wiring. A foreign installation with no rename record is informational. A foreign hook can legitimately point at a shared skill outside the host directory. Resolve its target before classifying it as stale. [Host migration](../../skills/super-azhou-doctor/references/host-migration.md)
- Bound the verifier process wait and output drain with the same deadline. Descendants can keep the output pipe open after the direct child exits.
- When rendering PowerShell commands, double typographic apostrophes as well as ASCII apostrophes inside single-quoted arguments. PowerShell accepts them as quote delimiters. On Windows, request data-read or directory-list access when holding a path component. An attribute-only handle does not enforce the needed sharing constraint. [CLI implementation](../../scripts/azhou_hub.py) · [Windows path guard](../../scripts/azhou_windows_path_guard.py)
- Select and validate the scope command’s temporary root before creating anything. The default temporary-directory discovery probes writability, which can write into a repository before the boundary is known. Rebuild isolated index entries to clear copied stat-cache metadata so a candidate edit is observed even if file timestamps happen to match.
- When a state migration reads a directory that is itself an earlier migration target, leave that prior target’s receipt out of the new payload. It describes the prior migration. A new target receives its own receipt. [State migration](../../scripts/azhou_runtime_state.py)
- Recheck the selected integration source and lock after materializing a snapshot and before publishing it. This detects input or commit drift during materialization without conferring ownership over the native installation. [Snapshot implementation](../../scripts/integration_common.py)
