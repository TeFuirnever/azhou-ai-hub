# Super Engineering Kit

Super Engineering Kit combines three independently maintained components in native plugin candidates for their supported host surfaces. pstack supplies the default engineering workflows. Cursor Engineering Toolkit supplies CLI guidance, PR review and verification workflows. Agent Compatibility runs an explicit project check when requested. The upstream names, source versions, notices, and licenses remain separate.

## Build a candidate

From a Hub checkout with Python 3.11 or newer, preview the exact sources, then build to a new output directory.

~~~bash
python scripts/azhou_hub.py integrations super-engineering-kit plan --host codex
python scripts/azhou_hub.py integrations super-engineering-kit build --host codex --output /absolute/path/to/new-kit
~~~

The output has one native plugin manifest and a `components.json` build receipt. Building does not register the plugin, change any settings, enable a hook, or connect an MCP server. The released pstack components and standalone installers are unchanged.

Test the candidate in a disposable Codex profile before changing any existing installation. Do not enable the combined plugin alongside the three standalone packages in a daily scope until coexistence and migration have been verified.

## Build and try the Pi Skills-only package

Pi uses its own native package format. The kit exposes 63 selected Skills: 55 portable pstack workflows and engineering standards, seven Cursor Toolkit Skills (including two independent review rubrics, not dispatch), and the locked Agent Compatibility scanner as `/skill:scan-agent-compatibility`. It does not expose the full compatibility score, the Thermos workflow, pstack fan-out or native reviewer roles. It ships no extension or startup Hook and registers no MCP servers. Pi’s PR Review Canvas renders complete saved PR pages to local HTML without fetching, starting a server, or posting comments. The Pi statechart command checks approved disposable TLA+ models with explicitly installed Java and the pinned TLC jar; Lean and image rendering remain held.

~~~bash
python scripts/azhou_hub.py integrations super-engineering-kit plan --host pi
python scripts/azhou_hub.py integrations super-engineering-kit build --host pi --output /absolute/path/to/new-pi-kit
~~~

Inspect `components.json` and review the package before trusting the target project. From a trusted project, register the **version-specific local build directory** with Pi:

~~~bash
pi install --local /absolute/path/to/new-pi-kit
pi list
pi
~~~

In the new session, `/skill:cli-for-agents` selects the CLI Skill. Pi references the local package in place; do not delete or move it while registered. Use one source for overlapping Skills: a standalone package or a project Skill directory with the same names can shadow this one. Do not add the kit to such a project until you choose which package should supply those names. To remove the registration run `pi remove --local /absolute/path/to/new-pi-kit` in that project. Install and removal require project trust; the builder never grants trust. Use the [Pi package guide](https://docs.earendil.com/pi/latest/packages) for native lifecycle options.

Pi 1.11.0 on macOS was checked in an isolated offline project: native project registration, 52 exact command paths, no discovery when trust is denied, and removal. The five earlier writing and engineering additions also passed explicit Skill expansion against a loopback fixture with tools disabled. Four additional formal-verification and summary workflows were checked in the same bounded native lifecycle with 56 exact command paths and expanded through the tool-free loopback. An additional architect projection supports bounded local design sketches, requires explicit write authorization, and holds independent arena; native discovery and tool-free expansion cover 60 names. The additional poteto-help projection routes only to available Pi Skills and does not run work. The babysit projection adds a bounded read-only watcher checked against a synthetic gh executable; missing locked dependencies stop. Local Z3 and video fixtures exercise a real verifier and renderer without publishing. This is native lifecycle and message transport evidence, not live model behavior or daily migration. Bounded `recall` uses explicitly approved redacted conversation bundles or a project state capsule; `automate-me` drafts a mode Skill from confirmed direct user answers. The selected-material reflect workflow requires the separately installed current Session Insights validator and user-approved complete redacted conversation evidence; it never scans session stores. The verification Skill targets `.agents/skills` in the selected project and does not expose the dispatch-gated maintenance Skill. The explicit scanner may fetch locked npm dependencies when invoked; installation does not run it. See the [coverage inventory](https://github.com/TeFuirnever/azhou-ai-hub/blob/main/docs/pi-engineering-kit-coverage.md) for what remains gated.

## Antigravity: native Skills-only build candidate

Antigravity uses its own native plugin manifest. This candidate exposes 52 selected
Skills, including the two distinct review rubrics, the offline PR Review Canvas,
and the scanner-only compatibility check. The shared catalog records packaging
availability; it does not claim independent dispatch or live model execution.

~~~bash
python scripts/azhou_hub.py integrations super-engineering-kit plan --host antigravity
python scripts/azhou_hub.py integrations super-engineering-kit build --host antigravity --output /absolute/path/to/new-antigravity-kit
agy plugin validate /absolute/path/to/new-antigravity-kit --strict --json
~~~

The build uses Node and the pinned pstack Antigravity generator. It does not
install or register agents, hooks, MCP servers, or a model-sheet workflow. The
Antigravity CLI 1.6.1 native install/list/repeat/uninstall was verified with an
empty disposable profile on macOS; the registered Skill names and installed files
matched the built package. This does not establish Desktop command invocation,
trust or independent review. Do not treat candidate validation as authorizing
changes to a daily profile. For exact evidence, see the
[native receipt](../evidence/super-engineering-kit-antigravity-2026-12-22.md).

## ZCode: native Skills-only marketplace build candidate

Build and inspect the local marketplace containing one plugin with 31 selected
pstack Skills and the shared offline PR Review Canvas (32 Skills total). The CLI registration and removal do not establish Desktop invocation,
independent reviewer dispatch, or project-scoped installation.

~~~bash
python scripts/azhou_hub.py integrations super-engineering-kit plan --host zcode
python scripts/azhou_hub.py integrations super-engineering-kit build --host zcode --output /absolute/path/to/new-zcode-kit
zcode plugins validate /absolute/path/to/new-zcode-kit/super-engineering-kit --json
zcode plugins marketplace add /absolute/path/to/new-zcode-kit
zcode plugins install super-engineering-kit@azhou-engineering-kit
zcode skills list --json
~~~

ZCode CLI 0.18.4 registers this as user-scoped; the builder never changes your
installation. Inspect the qualified names and the nested plugin receipt first.
Remove only this plugin via native uninstall and remove its marketplace separately.
No agent roles, Hook, MCP, slash-command or live model invocation is claimed.
The offline PR Review Canvas renders complete saved diff and review-comment pages
to local HTML using the same renderer as Pi and Antigravity. It does not fetch
PRs or post comments, and is not independent review. Other Toolkit Skills and
the compatibility scanner remain held. See the [native receipt and canvas
checks](../evidence/super-engineering-kit-zcode-canvas-2026-12-24.md).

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

The candidate covers the three Hub-maintained component surfaces, not every entry in the upstream Cursor marketplace. See the [support matrix](support-matrix.md#optional-integrations) for the bounded host evidence. The tested Codex surface is native Skill discovery plus explicit project role discovery; no new live reviewer-model turn is claimed there. ZCode Desktop and Antigravity Desktop runtime workflows, and migration of daily installs are not claimed by this candidate.
