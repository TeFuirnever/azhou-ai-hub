# Maintainer host installation records for Hub 4.0.0

On 2026-12-19, the maintainer Mac (macOS 27.3) moved its existing Hub installations to [Hub revision `81b6bdc2`](https://github.com/TeFuirnever/azhou-ai-hub/commit/81b6bdc23d4d225b31484c49026a07002e11534d), the published `v4.0.0` release commit. This record covers installed bytes, registration state and host-native discovery for Hub Skills, Agent Rules Books, Super Workbench and Agent Compatibility, plus two observations outside the rollout. It does not claim Desktop panel behavior, model output quality or acceptance of the pstack `0.15.51` candidate. Private receipts keep local paths, per-file hashes and command logs outside Git.

## Hub Skills and Agent Rules Books

**Installation.** One maintainer workspace project received all 24 canonical Skills as managed copies: `setup --managed --mode copy` with one reviewed plan per Skill, run from a shallow official checkout of `81b6bdc2` kept in a durable local release archive. The project's `.agents/skills` root serves the Codex engine, ZCode and Antigravity Desktop; its `.claude/skills` root serves Claude Code. Each root holds 24 receipts under `.azhou/hub/receipts/`. Twenty earlier unmanaged copies in `.agents/skills` were compared file by file against Hub history: every file that differed from the release matched a historical upstream blob, so none carried a local edit. They were preserved in a private backup before replacement. The 14 Agent Rules Books in `.agents/skills` were already byte-identical to the release and stayed unmanaged copies; Claude Code reaches them through 14 relative links in `.claude/skills`.

**Installed bytes.** A recursive comparison found all 24 packages in each root identical to `skills/<name>` in the checkout, and all 14 books identical to `packages/agent-rules-books/skills/<name>`. `doctor --target <root> --json` reported `healthy` for both roots: 52 checks passed and 2 were skipped because no host root or repository verification was requested.

**Discovery.**

- Codex engine: Hub Doctor `--harness-project codex` used the Codex CLI bundled with ChatGPT Desktop 26.1215 (`codex-cli 0.179.0-alpha.5.1`, placed on `PATH`) and read the project's native catalog. `catalog_read` and `catalog_complete` were `true`, with 24 entries, all enabled, scope `repo`, resolved to the project's `.agents/skills`.
- Claude Code `2.1.353`: a headless session in the project listed all 24 `super-*` names and all 14 book names (names only). The same 24 `super-*` names were listed under `2.1.348` before the CLI updated itself.
- ZCode Desktop `4.2.1`: a session that was already running re-listed the replaced entries. No CLI catalog was captured.
- Antigravity Desktop `2.42.0`: not verified.

**Invocation.** The ZCode Desktop session loaded `super-azhou-info` from its managed copy and ran `info --json` against the checkout: revision `81b6bdc2`, `dirty: false`, 24 installable Skills. Claude Code and the Codex engine were checked for discovery only; no Skill invocation was run on either host.

This is a project-scope installation record from one machine. It does not replay the per-package loading checks of the 2026-12-08 host receipts for the 24-package catalog and makes no GUI behavior claim.

## Super Workbench 4.0.0

**State.** All three existing macOS user profiles carried Workbench 4.0.0 from the archived release package. ZCode registered `azhou-agent-inspector@azhou-agent-tools` 4.0.0 (registry `updatedAt` 2026-12-19T11:58Z, versioned cache 4.0.0), the Codex engine of ChatGPT Desktop had `azhou-agent-inspector@azhou-agent-tools` enabled with a 4.0.0 cache, and Antigravity Desktop carried `azhou-agent-workbench` 4.0.0 in its plugin directory.

**Installed bytes.** Ignoring `__pycache__`, the ZCode cache was identical to `plugins/zcode`, the Codex cache to `plugins/azhou-agent-inspector`, and the Antigravity directory to `plugins/antigravity` of the archived package.

**Registration.** The ZCode and Codex `azhou-agent-tools` marketplace entries point to a durable local archive of the 4.0.0 package. Before the change, the Codex registration kept its marketplace entry for the 3.0.0 archive beside the 4.0.0 cache. With the ChatGPT app closed, the native sequence `codex plugin marketplace remove azhou-agent-tools`, `codex plugin marketplace add <archive>/packages/azhou-agent-inspector` and `codex plugin add azhou-agent-inspector@azhou-agent-tools` returned version `4.0.0`. Parsing `config.toml` before and after showed every section outside that marketplace and plugin unchanged. The previous 4.0.0 cache copy, the configuration snapshot and the three native outputs remain in the private receipt.

**Observed load.** A ZCode Desktop 4.2.1 session started after the update exposed the 4.0.0 bundled `azhou-agent-inspector` Skill and its MCP tools. No panel, in-panel history or dashboard check was run on any host after the update, so the Desktop observations in the support matrix stay bound to their recorded revisions.

**Limits.** Codex `plugin list` did not return within two minutes while ChatGPT was running, nor within 60 seconds with the app closed after the re-registration; the cause was not diagnosed. Workbench behavior inside ChatGPT Desktop and Antigravity Desktop after the update was not checked.

## Agent Compatibility 1.0.0

The existing 1.0.0 installations on ZCode, Codex, Claude Code and Antigravity Desktop were not reinstalled. Plans built from `81b6bdc2` for the four hosts keep the recorded package digest and upstream source commit; the adapter digest differs from the plans recorded on 2026-12-12. Building the four host packages from `81b6bdc2` into a temporary directory produced trees identical to the recorded release sources, and the installed plugin caches matched those sources.

## Observations outside the rollout

- **pstack.** A read-only inspection found the Codex plugin cache at `0.15.51` (directory dated 2026-12-12), and Claude Code and ZCode at `0.15.38`. All three registrations were enabled; ZCode exposed its Skills in a live session. Each `azhou-hub` marketplace entry still pointed to a local checkout path that had been moved on 2026-12-13, so `codex plugin marketplace list` failed to load that marketplace. No pstack file, registration or version was changed. This is an installation observation, not acceptance of the candidate.
- **Retired Skill.** One unmanaged copy of a Skill retired in 4.0.0 remains in `.agents/skills`. The upgrade guidance leaves unmanaged copies alone, so it was not removed.
