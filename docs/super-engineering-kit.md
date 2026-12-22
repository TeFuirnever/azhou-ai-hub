# Super Engineering Kit

Super Engineering Kit combines three independently maintained components in one native plugin candidate for the Codex engine. pstack supplies the default engineering workflows. Cursor Engineering Toolkit supplies CLI guidance, PR review and verification workflows. Agent Compatibility runs an explicit project check when requested. The upstream names, source versions, notices, and licenses remain separate.

## Build a candidate

From a Hub checkout with Python 3.11 or newer, preview the exact sources, then build to a new output directory.

~~~bash
python scripts/azhou_hub.py integrations super-engineering-kit plan --host codex
python scripts/azhou_hub.py integrations super-engineering-kit build --host codex --output /absolute/path/to/new-kit
~~~

The output has one native plugin manifest and a `components.json` build receipt. Building does not register the plugin, change any settings, enable a hook, or connect an MCP server. The released pstack components and standalone installers are unchanged.

Test the candidate in a disposable Codex profile before changing any existing installation. Do not enable the combined plugin alongside the three standalone packages in a daily scope until coexistence and migration have been verified.

## Enable reviewer roles in one Codex project

Codex 0.177.1 loads Super Engineering Kit Skills from the native plugin but does not discover the bundled role assets as host agents. Use this explicit step only for a project that needs the two Toolkit reviewers or the four Agent Compatibility roles. pstack keeps its existing Codex ad-hoc dispatch; its Markdown role references are not registered. Preview the destination and filenames first:

~~~bash
python scripts/azhou_hub.py integrations super-engineering-kit roles --host codex --project /absolute/path/to/project
python scripts/azhou_hub.py integrations super-engineering-kit roles --host codex --project /absolute/path/to/project --apply --plan-id '<reviewed-plan-id>'
~~~

Use the `plan_id` from the first command in the second. The command only populates a new `.codex/agents/` in the chosen project. It never replaces or merges a different existing role directory, grants project trust, edits config, changes global roles, or starts any agent. If the exact roles are already present, it makes no changes. Launch a new session in a trusted project to use those roles. Project role publication is a POSIX candidate; Windows and daily migration are not claimed.

## What stays separate

- Default `thermos` and its two reviewer roles use the pstack implementations. The Toolkit variants retain their own entries with a `cursor-toolkit-` prefix wherever names collide. The generated dispatch instructions target the actual native names.
- `check-agent-compatibility` is on demand. Its locked scanner can fetch dependencies when that check runs; installing the combined plugin does not run it.
- pstack's SessionStart is not registered by this candidate. Its sources remain in the upstream package for explicit, separately validated opt-in.
- Super Workbench is an independent plugin. Its existing installation IDs and feature connections are not part of the combined plugin.

The candidate covers the three Hub-maintained component surfaces, not every entry in the upstream Cursor marketplace. See the [support matrix](support-matrix.md#optional-integrations) for the bounded host evidence. The tested Codex surface is native Skill discovery plus explicit project role discovery; no new live reviewer-model turn is claimed there. ZCode, Antigravity, Pi, and migration of daily installs are not claimed by this candidate.
