# Upstream and import record

## Sources

The shipped plugin is assembled from three components of one upstream
repository, plus work this Hub authors. Each source keeps its own directory so
a component can be re-imported by replacing that directory alone.

| Directory | Source | At commit |
| --- | --- | --- |
| `pstack/` | [cursor/plugins `pstack`](https://github.com/cursor/plugins/tree/main/pstack) | `8b41f6814e682e6c9614ab8537724a0dc72bdc3a` |
| `components/cursor-team-kit/skills/` | [cursor/plugins `cursor-team-kit`](https://github.com/cursor/plugins/tree/main/cursor-team-kit) | same |
| `components/thermos/skills/` | [cursor/plugins `thermos`](https://github.com/cursor/plugins/tree/main/thermos) | same |
| `hub-skills/` | this Hub | n/a |

Upstream ships `pstack`, `cursor-team-kit` and `thermos` as sibling components
of one repository. `pstack/` alone does not carry `deslop`, `fix-ci`,
`fix-merge-conflicts`, `get-pr-comments`, `make-pr-easy-to-review`,
`what-did-i-get-done`, `thermos` or either `thermo-nuclear-*` review, so
importing only `pstack/` drops them. `NOTICE-skills.md` attributes the
distribution to the three sources listed above and its table maps one to one to
these directories.

All licenses are MIT. The copyright notices and license terms travel beside
this file and beside the files they cover.

## Patches

`patches/` is a quilt-style queue over the assembled source. One file per
upstream defect, ordered in `patches/series`. Each file carries a DEP-3 header
(`https://wiki.debian.org/Specification/dep3`), and its `Forwarded` field says
whether an upstream pull request is open. A patch is a loan. It is deleted, and
its `series` line dropped, on the day upstream merges the fix.

A patch with `Forwarded: no` is a defect this queue is carrying that has not
been sent upstream yet.

## Building

```sh
node tools/build-harness.mjs
```

The build copies the assembled source and upstream's own
`scripts/generate-pstack-harness-trees.mjs` into a scratch directory, applies
`patches/series` there, and runs the generator to emit `harness/`. Upstream's
generator is not modified. A Claude tree may exist in scratch, but the Hub
publishes only the supported output trees, with restored upstream provenance.

Two failures are reported rather than absorbed. A patch that does not apply
stops the build. A patch that applies but changes none of the files it declares
also stops the build, because that is what upstream already carrying the fix
looks like.

`harness/` is generated output and is committed so the package can be read
without running a build. Re-run the generator after editing any source or
patch, and commit the result.

## Current distribution and remaining validation

The Hub publishes three generated trees from the source and adapter
documents: `harness/pstack/codex/`, `zcode/` and `skills-root/`. Each carries 70 skills; the additional `zcode-plugin/`
surface holds 41 commands and bundles the same 70 skills, and the Codex
native plugin holds 41 prompts.
`scripts/integration_pstack.py` reads `harness/pstack/codex/`. The
superseded fork-port directories (`plugins/`, `tests/`, `tla/` and
`lean/`) have been removed; this `tools/` directory holds the quilt
builder, not the old sync-based port.

The quilt currently has 22 patches: 17 upstream-defect patches and five
Hub-specific adjustments (distribution identity, test type-narrowing,
command/agent namespace guides, Claude model-sheet alignment, and conservative
worktree-audit classification). The 17
`Forwarded: no` upstream-defect patches still need upstream review/forwarding
or replacement when upstream adopts a fix. The current pinned import is
`8b41f6814e682e6c9614ab8537724a0dc72bdc3a`
(upstream plugin `0.15.51`; the 0.15.37 and 0.15.38 version-stamp patches
left the queue with the 2026-11-18 re-pin because the pristine tree now
carries a version the installed 0.15.38 cache key already differs from);
upstream revisions must be compared and re-validated, not pulled silently. The 2026-12-11 re-pin retains all 22 patches; 0018 and 0022 only refresh matching context. Cursor Team Kit, Thermos, the upstream generator, and the pstack license are byte-identical across the re-pin. Added upstream Skills: `no-prose` and `reframe`. The source pin is an official Cursor main commit, not a GitHub release or a live host installation.

The Hub-owned worktree-cleanup playbook overrides the pinned upstream
cleanup instructions to protect untracked, ignored and lease-owned files.
No safe/scratch classification authorizes force removal or recursive deletion.

Remaining acceptance is behavioral: real workflows and model dispatch on
each relevant host, lifecycle trust and host-specific invocation, plus
documented update/rollback. A registered plugin, readable skill or passing
generated-tree test is not sufficient evidence of a live workflow.
