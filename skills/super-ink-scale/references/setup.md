# Setup

Copy the whole package into the Skill location supported by the chosen harness. No installer, credential change, plugin enablement, or privileged host changes are performed by this package. Use Python 3.10+ and Git 2.30+ for the read-only inventory helper, and an evaluation harness that can separate sessions and record actual instruction exposure and tool reads. Use existing approved model access and a separate judge model. If those capabilities or permission to send repository material are missing, deliver the inventory and check plan without claiming evaluation or pruning.

Verify the tool is available with `python --version` and `git --version`. Resolve the source package explicitly, then run:

```bash
python /path/to/super-ink-scale/scripts/inventory.py --repo /path/to/checkout --revision HEAD
```

The helper writes JSON to stdout and reads only committed Git path, blob and size metadata. No installation, worktree change, or checkout of the revision is required. This is a candidate list, not an inventory verdict: check explicit includes/imports, misclassified human docs, nested packages, out-of-tree paths and untracked host rules separately; document every hold or exclusion. Never follow a symlink merely because its name matches. Verify the command against a pinned revision before reading prose.

## Wayfinding gateway

Run one instance per audit or evaluation replicate. Pin the commit, allow only operator-approved committed documents, and mark the authorities the handoff needs. For example:

```bash
python /path/to/super-ink-scale/scripts/wayfinding.py --repo /path/to/checkout --revision HEAD --allow docs/agents/domain.md --require docs/agents/domain.md
```

Send one JSON object per stdin line. Keep stdin open while reading each response. The tool only reads allowlisted, regular UTF-8 document blobs up to 64 KiB. Document names can use `.md`, `.mdx`, `.mdc`, `.rst`, or the legacy `.cursorrules` name, including root documents such as `CONTRIBUTING.md`. Inventory classifications do not grant or restrict navigation access. It never follows symlinks, reads the dirty checkout, or writes the repository.

- `{"action":"list","prefix":"docs/"}` returns repository-root-relative paths, e.g. `docs/agents/`. An empty prefix lists the root of the allowed tree, even when `--repo` points at a checkout subdirectory.
- `{"action":"read","paths":["docs/agents/domain.md"]}` returns the exact committed text and blob ID for each opened file (at most eight per request). Paths outside scope are not opened.
- `{"action":"finish","sources":["docs/agents/domain.md"]}` returns `ready` and exits zero only if all required paths were opened and cited and every cited path was opened in this process. Otherwise it returns `blocked` with `unopened` and `uncited` paths; the same process can then read and retry. EOF before readiness exits nonzero. Start fresh after changing the revision or scope.

A ready receipt proves document delivery and source binding in this gateway, not model understanding, native harness injection, semantics of the final answer, or permission to publish.
