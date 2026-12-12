# Super Engineering Kit

Super Engineering Kit combines three independently maintained components in one Claude Code plugin candidate. pstack supplies the default engineering workflows. Cursor Engineering Toolkit supplies CLI guidance, PR review and verification workflows. Agent Compatibility runs an explicit project check when requested. The upstream names, source versions, notices, and licenses remain separate.

## Build a candidate

From a Hub checkout with Python 3.11 or newer, preview the exact sources, then build to a new output directory.

~~~bash
python scripts/azhou_hub.py integrations super-engineering-kit plan --host claude-code
python scripts/azhou_hub.py integrations super-engineering-kit build --host claude-code --output /absolute/path/to/new-kit
~~~

The output has one native plugin manifest and a `components.json` build receipt. Building does not register the plugin, change any settings, enable a hook, or connect an MCP server. The released pstack components and standalone installers are unchanged.

Claude Code can inspect the output with its native plugin validator. To try it, use the explicit native plugin directory option in a disposable session before changing any existing installation. Do not enable the combined plugin alongside the three standalone packages in a daily scope until coexistence and migration have been verified.

## What stays separate

- Default `thermos` and its two reviewer roles use the pstack implementations. The Toolkit variants retain their own entries with a `cursor-toolkit-` prefix wherever names collide. The generated dispatch instructions target the actual native names.
- `check-agent-compatibility` is on demand. Its locked scanner can fetch dependencies when that check runs; installing the combined plugin does not run it.
- pstack's SessionStart is not registered by this candidate. Its sources remain in the upstream package for explicit, separately validated opt-in.
- Super Workbench is an independent plugin. Its existing installation IDs and feature connections are not part of the combined plugin.

The candidate covers the three Hub-maintained component surfaces, not every entry in the upstream Cursor marketplace. Native Codex, ZCode, Antigravity, Pi, and migration of daily installs are not claimed by this candidate.
