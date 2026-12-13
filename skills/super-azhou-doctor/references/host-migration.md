# Azhou Doctor host install migration

Canonical renames move a package under its new `skills/<canonical-name>/` directory, but host-side wiring is not renamed with them: session hooks, host config entries and installed directories keep referencing the old name until an operator migrates them. The 2026-10-06 cross-harness research (`docs/research/2026-10-06-cross-harness-execution-evidence.md`, section 3.2) records the real failure: after a five-rename sequence, Claude Code `SessionStart`/`SessionEnd` hooks still referenced the pre-rename skill path, raised startup hook errors, and were only repaired by hand. This page is the standing host-side step for any future canonical rename.

## Read-only probe

`doctor --host-root` extends the diagnostic with a migration scan. It compares every observed skill name against the canonical package list and reports one `host_migration` check. It never mutates the host:

~~~bash
python scripts/azhou_hub.py doctor --host-root <host-root> --json
~~~

Pass the directory that contains `skills/` to `--host-root`. If you are also checking a specific installation directory, pass that directory to `--target` instead.

The probe reports:

- An entry with a name in the rename map is an informational old-name match. Neither a name nor the presence of the canonical replacement proves this entry is owned by Hub. Other non-canonical entries are informational foreign skills.
- References to non-canonical skill directories in string values of depth-1 JSON and TOML configuration files are checked as paths. A match is a directory reference, not proof of an active hook. The package manager’s `.skill-lock.json` is inventory, not hook configuration, and is skipped. An absolute reference is checked at its own location; a relative reference is checked under the specified host root. An existing directory is informational, not proof that a particular hook command works.

An unambiguous missing referenced directory fails the migration check. Ambiguous shell quoting and unscanned roots warn instead. Neither result grants permission to remove or change anything.

## Migration steps (operator actions)

1. Run the read-only probe against the explicit host root. For a missing reference, first verify whether it is an active hook and who owns it.
2. Change a Hub hook only after confirming it points to a retired Hub package. Keep unrelated hooks unchanged. Start a fresh session and check that the hook actually runs.
3. Leave old-name matches alone unless a matching install record or independently verified package provenance identifies the old Hub copy. Its name, the rename table, or a current replacement alone is not enough.
4. Re-run the probe. Informational entries need not be removed to pass.

## Known rename map

Canonical renames recorded in `CHANGELOG.md` (#178-#183, the #326 brand-prefix pass and #496):

| Renamed away | Canonical now |
| --- | --- |
| ci-test-reliability | super-ci-test-reliability |
| prose-standard | super-prose-standard |
| repo-pedant | super-repo-pedant |
| lavish | super-lavish |
| llm-wiki | super-llm-wiki |
| arch-doc | super-arch-doc |
| archify | super-archify |
| asd-ste100 | super-asd-ste100 |
| ask-azhou | super-ask-azhou |
| autoresearch | super-autoresearch |
| azhou-doctor | super-azhou-doctor |
| azhou-info | super-azhou-info |
| azhou-setup | super-azhou-setup |
| azhou-verify | super-azhou-verify |
| eli5 | super-eli5 |
| excalidraw-diagram | super-excalidraw-diagram |
| gh-axi | super-gh-axi |
| session-insights | super-session-insights |

`super-ci-test-reliability`, `super-prose-standard`, `super-llm-wiki` and `super-autoresearch` (the latter retired with #333) are maintainer retirements recorded in `CHANGELOG.md`: no canonical replacement exists, so the reinstall clause of migration step 3 does not apply to them — verify the package provenance before removing a confirmed residual copy, and record the removal. For these retired targets a stale hook entry is removed outright once confirmed unused rather than rewritten per step 2: no canonical replacement exists to install, and rewriting to the retired name only leaves a dead reference that keeps the check failing.

A future canonical rename lands its host-side migration guidance in the same commit as the rename; this page is the runbook step those commits update.
