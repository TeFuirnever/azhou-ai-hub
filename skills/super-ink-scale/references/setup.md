# Setup

Copy the whole package into the Skill location supported by the chosen harness. No installer, credential change, plugin enablement, or privileged host changes are performed by this package. Use Python 3.10+ and Git 2.30+ for the read-only inventory helper, and an evaluation harness that can separate sessions and record actual instruction exposure and tool reads. Use existing approved model access and a separate judge model. If those capabilities or permission to send repository material are missing, deliver the inventory and check plan without claiming evaluation or pruning.

Verify the tool is available with `python --version` and `git --version`. Resolve the source package explicitly, then run:

```bash
python /path/to/super-ink-scale/scripts/inventory.py --repo /path/to/checkout --revision HEAD
```

The helper writes JSON to stdout and reads only committed Git path, blob and size metadata. No installation, worktree change, or checkout of the revision is required. This is a candidate list, not an inventory verdict: check explicit includes/imports, misclassified human docs, nested packages, out-of-tree paths and untracked host rules separately; document every hold or exclusion. Never follow a symlink merely because its name matches. Verify the command against a pinned revision before reading prose.
