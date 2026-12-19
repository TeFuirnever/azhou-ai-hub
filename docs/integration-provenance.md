# Package provenance and updates

This ledger records optional integration provenance and historical retirements.

来源、安装和运行是三层不同证据：包内来源记录不能证明宿主已经调用；原生安装成功不能证明模型身份或视觉效果。本页不把历史目录名、旧 source lock 或验收报告当作当前实现。

## Current package inputs

Each project's `hub-package.json` declares its repository/import provenance, native runtime version where one exists, license status and `runtime_paths`. The shared adapter resolves the in-repository package and fingerprints the current files and executable bits selected by those paths on every plan. There is no tracked external source lock. A receipt field named `source_lock_sha256` is the digest of that derived manifest and its current files, not a separately maintained pin. Commit fields identify original import provenance; they do not identify the current Hub revision or guarantee that the current package bytes equal an upstream commit.

| Integration | Complete project and provenance | Runtime version and rights |
| --- | --- | --- |
| pstack | [packages/pstack-agent-harness](../packages/pstack-agent-harness/README.md), assembled from three upstream components of [cursor/plugins](https://github.com/cursor/plugins) (pstack, six cursor-team-kit skills, three thermos skills) at commit `8b41f6814e682e6c9614ab8537724a0dc72bdc3a`; downstream defects ride the patch queue at [patches/series](../packages/pstack-agent-harness/patches/series) | Hub distribution `0.15.51` (pinned upstream `0.15.51`), MIT with retained Cursor Team Kit and thermos notices |
| Azhou Agent Workbench | [packages/azhou-agent-inspector](../packages/azhou-agent-inspector/README.md), whose ZCode adapter derives from [zcode-tps-monitor](https://github.com/TeFuirnever/zcode-tps-monitor) at commit `e23245990d525f333d59318abbd20bb2aa8dfda1` | Candidate `4.0.0`; MIT code, CC BY-NC-ND 4.0 Azhou artwork |
| Agent Compatibility | [packages/agent-compatibility](../packages/agent-compatibility/README.md), based on [cursor/plugins](https://github.com/cursor/plugins) at commit `8b41f6814e682e6c9614ab8537724a0dc72bdc3a` | Plugin `1.0.0`, MIT; locked npm scanner `0.1.7`, ISC |
| Cursor Engineering Toolkit | [packages/cursor-toolkit](../packages/cursor-toolkit/README.md), preserving three [cursor/plugins](https://github.com/cursor/plugins) components at commit `8b41f6814e682e6c9614ab8537724a0dc72bdc3a` | Candidate `1.0.0`, MIT with component licenses retained |
| Model router (retired; historical row) | Agent Orchestration Kit, a local continuation of [donvito/codex-astra-luna-orchestrator](https://github.com/donvito/codex-astra-luna-orchestrator) at continuation commit `4d1a2081f96cdab8a9ea0fe3d357312471546dcc`; the package directory was physically removed on 2026-11-12 and Git history is the traceability record | Unreleased package; Apache-2.0, with the notice obligation surviving for any distribution made from the historical bytes |
| Legacy startup-animation (retired; historical row) | `packages/codex-startup-animation/`, physically removed on 2026-11-12 after the reviewed receipt-ownership handoff; Git history holds the exact bytes and the dated evidence below remains historical | Runtime `0.7.1`, build `8`; unlicensed upstream-derived bytes with no distribution authorization; Agent Skin's MIT status does not extend to them |

The package descriptors' commit fields record original import provenance. Their current local package trees are the installation inputs; an original commit alone does not reconstruct later Hub changes. The adapter never resets or commits another source tree, and it never silently substitutes an upstream HEAD for the maintained package.

Only each manifest's declared runtime paths are initially materialized under the workspace's ignored `.azhou/hub/sources/<integration>/<digest>` directory. The receipt stores the frozen manifest, input digest and recovery data. That private snapshot remains available for owned recovery or cleanup if package files later change. Private paths, pre-install bytes, raw evidence, generated outputs and private artwork stay outside Git. A runtime update requires a new plan against the current package; do not silently adopt changed target files.

## Agent Compatibility source

The [pilot package](../packages/agent-compatibility/README.md) preserves the MIT-licensed upstream plugin at commit `8b41f6814e682e6c9614ab8537724a0dc72bdc3a`, tree `15e6ab7fb112967ab0933cb80147cb674e2a4444`. Its build verifies that Git tree before rendering host layouts. The npm lockfile pins the separate scanner and its dependencies. Hub renders Agent metadata and adapts scanner invocation in generated files. Native host managers own their plugin registrations; Codex's separate personal role files remain outside the plugin manager's lifecycle. The [dated user-install record](../evidence/agent-compatibility-global-2026-12-12.md) binds observed registrations and task outcomes to their candidate fingerprints and host versions.

## Cursor Engineering Toolkit source

The [toolkit package](../packages/cursor-toolkit/README.md) retains the complete MIT-licensed Thermos, CLI for Agents and Cursor Team Kit directories at commit `8b41f6814e682e6c9614ab8537724a0dc72bdc3a`. Its manifest records their individual Git tree identities, which the builder verifies before selecting workflows and rendering host adapters. Thermos also ships through pstack, so discovery must be checked when both integrations are enabled.

## pstack: source and generation chain

The current source is the assembled distribution under [packages/pstack-agent-harness](../packages/pstack-agent-harness/), recorded in its [UPSTREAM.md](../packages/pstack-agent-harness/UPSTREAM.md): pristine `cursor/plugins` components at commit `8b41f6814e682e6c9614ab8537724a0dc72bdc3a` (`pstack`, six cursor-team-kit skills, three thermos skills plus both thermos agents), Hub-authored `hub-skills/`, `hub-adapters/` and `hub-runtime/`, and a quilt patch queue under `patches/` carrying one DEP-3 patch per upstream defect. `node tools/build-harness.mjs` assembles those sources, applies `patches/series`, runs upstream's own `generate-pstack-harness-trees.mjs` unmodified, and emits the runtime trees under `harness/pstack/`. The build refuses a patch that changes none of the files it declares, which is also the signal that upstream carries the fix and the patch should leave the queue.

### Retired fork-and-sync record (historical)

The earlier package was a local fork of Michael Denyer's Claude Code port ([`356c6e0`](https://github.com/michael-denyer/pstack-claude/commit/356c6e0f978df729eb16f227d795f34d221c5aad), origin `TeFuirnever/pstack-agent-harness`), maintained as Hub version `0.9.103`. It tracked its three upstream inputs through `tools/upstream.json` pins (`pstack` `7b353f78`, cursor-team-kit `e46364b`, thermos `118e73b`), reconciled updates with `tools/sync.mjs`, declared intentional divergence in `tools/forks.json`, and stamped releases with `tools/generate.mjs` plus a package-root `VERSION`. A primary-source audit on 2026-10-25 verified those pins against GitHub's Git API (172, 29 and 10 blobs respectively); the [dated evidence](../evidence/optional-integrations-2026-10-25.md) records the earlier retrieval limitation and its supplementary audit. That tooling, the fork tree `plugins/pstack/`, the package test suite and the TLA+/Lean models were retired when the package moved to pristine sources plus the patch queue. This paragraph is their provenance record, not current behavior.

### The installed object

The maintained native marketplace name is `azhou-hub` — renamed from the fork-era `pstack-claude` on 2026-11-12, converging with the ZCode channel's existing marketplace name — and its distributed plugin identifier is `pstack-azhouzhou@azhou-hub`. Installs registered under the old name keep working; the adapter resolves each owned install's removal, doctor and reconciliation identity from its receipt (recorded `native_identity`, or the legacy `pstack-azhouzhou@pstack-claude` name for receipts that predate recorded identities), never from the current constants. The Hub candidate is now `0.15.51` (re-pinned 2026-12-11 from upstream `cursor/plugins` main at `8b41f6814e682e6c9614ab8537724a0dc72bdc3a`; host installs remain at their receipt-recorded versions until the separately scoped rolling upgrade). On 2026-11-12 the maintainer machine's production `~/.codex` registration was migrated through the host's native plugin manager to `pstack-azhouzhou@azhou-hub` at 0.15.37, with the model sheet byte-identical and no old-name residue ([migration receipt](../evidence/pstack-azhouzhou-host-migration-2026-11-12.md)); pre-rename installs on other machines stay lifecycle-manageable through the receipt resolution above. On 2026-11-18 the maintainer machine's Claude Code plugin was updated to `0.15.38` through `claude plugin update` from the same directory-source marketplace ([update receipt](../evidence/pstack-azhouzhou-claude-update-2026-11-18.md)); the step adds installed-byte identity only, no invocation or hook-trust claim. Plugin names and versions alone do not establish the installed source bytes.

The Hub registers the **explicit absolute path of its private package snapshot**, whose `.agents/plugins/marketplace.json` resolves `pstack-azhouzhou` from `./harness/pstack/codex`. User installation instructions select the maintained Hub package; upstream repositories remain source-update and attribution references. After installation, the adapter compares the native marketplace root and source, the plugin's local source path, and the installed runtime files with the selected snapshot and its per-plan fingerprint. This prevents a familiar plugin name from concealing installation of different bytes.

Codex owns the plugin registration and installed cache. The Hub owns its snapshot and receipt. Extra Skills, hooks or other unlisted source files invalidate the installation check. The source's Bun bootstrap may later generate `skills/poteto-mode/scripts/node_modules` using its frozen production lockfile; the adapter reports that dependency runtime separately and does not treat an install marker as a content audit. Unrecorded generated dependencies are not silently deleted by Hub removal.

## Model router: retired integration (historical record)

The Agent Orchestration Kit model-router entry is retired: the package directory, its Hub adapter, the integration registries and the coexistence suites were physically removed on 2026-11-12. This section keeps the provenance record; Git history holds the exact removed bytes, and the dated evidence below remains historical, not current acceptance.

The retired package was a local continuation of [donvito/codex-astra-luna-orchestrator](https://github.com/donvito/codex-astra-luna-orchestrator) at continuation commit `4d1a2081f96cdab8a9ea0fe3d357312471546dcc`. Its adapter staged only paths declared in the package's `runtime_paths` — the native installer, native discovery helper, balanced profile and Apache license — and the native installer coordinated `config.toml`, the managed instruction block, six role files and its ownership state. The selected files declared Sol `gpt-6.1-sol` with `high` effort for the root default and reviewer; Luna `gpt-6-luna` with `max` effort for explorer, worker, tester and researcher; and the bounded `astra-specialist` role using `gpt-6-astra` with `medium` effort. These were configuration declarations; live model identity always required actual dispatch and runtime metadata.

The [2026-10-25 native record](../evidence/optional-integrations-2026-10-25.md) rejected an isolated attempt that would make the same-named `astra-orchestrator` Skill visible twice, restored the earlier target state, and a subsequent isolated installation reused the already visible, identical-hash Skill without writing it. The [2026-10-26 native acceptance](../evidence/pstack-orchestrator-native-acceptance-2026-10-26.md) repeated the then-current package's install through the Hub entry in a throwaway `HOME` and recorded the shared-home coexistence loop with pstack for those source bytes. These are historical results for the inspected source and machine; they do not authorize assuming an old directory still exists, and the coexistence checks they exercised no longer ship.

An installation that still exists on a machine is no longer managed from this repository; remove it with the retired package's own uninstall path from the retained old releases. Uninstall it before installing pstack: the pstack adapter refuses a `config.toml` that still mentions the retired router without a Hub ownership receipt.

## Retired desktop integration

See the [retirement and recovery record](decisions/agent-skin-retirement.md).

### Program and material licenses

| Material | Declared rights and handling |
| --- | --- |
| pstack code, Skills and adapted components | MIT. Retain `LICENSE`, `LICENSE-cursor-team-kit`, `LICENSE-thermos`, `NOTICE.md`, `NOTICE-skills.md` and the generated portable notices. |
| pstack's existing tracked icon | Its exact source bytes remain in the package snapshot and are accompanied by the source repository's license/notice material. It is an existing source asset, not newly generated Azhou artwork. |
| Agent Orchestration Kit selected code/profile (retired) | Apache-2.0. The package is physically removed; any use of the historical bytes from Git history or the retained old releases must retain the Apache-2.0 license and notice. |
| Startup-animation program / Agent Skin copy | The historical legacy copy (physically removed on 2026-11-12; its bytes remain in Git history) has no recorded open-source license grant; the Hub root license does not apply to it, and it must not be republished. The current `packages/agent-skin/` code was independently rewritten in #441 (2026-11-11) after the [derivative-surface audit](../evidence/agent-skin-derivative-surface-audit-2026-11-08.md) and is covered by the Hub root MIT license; its [upstream record](https://github.com/TeFuirnever/azhou-ai-hub/blob/1eeb03c6005ac08b2c852d6f61823181bcee4fe4/packages/agent-skin/UPSTREAM.md) keeps the original attribution. |
| Agent Skin art and derived bundles | Since 2026-11-13 the four build assets are the maintainer's own Azhou artwork, tracked in `assets/azhou/` under CC BY-NC-ND 4.0 with a notice; the brand follows the root `TRADEMARKS.md`. Bundles built from them may be shared non-commercially and unmodified with attribution. An optional Git-ignored `assets/private/` overlay replaces them locally and stays outside tracked source and distribution; the root MIT license covers neither. |

The four private input roles are the working character image, scene data, wallpaper image and application-icon source. A build must bind the actual packaged inputs to the reviewed build plan. Keeping files out of Git and validating their hashes addresses packaging provenance; it does not constitute visual review or a new redistribution permission.

## Updating package inputs

Updates happen in the canonical `packages/<name>/` project and remain subject to that project's source and license rules. They are not automatic tracking of an external branch.

1. Review the package's upstream provenance, current source material, license, native entry points and local changes. Keep updates within the package; do not point an adapter at a sibling checkout.
2. Review `hub-package.json` and adjust `runtime_paths` only when the native install or build path changes. Keep `commit` and `original_import_commit` as original provenance; do not rewrite them to the current Hub revision or claim that current files equal the base commit.
3. Make the normal package edits and run that package's own checks. The next integration plan hashes current files and executable modes under `runtime_paths`; no tracked per-file hash list needs manual renewal.
4. Review the plan and computed digest before applying it. An installed older package may require receipt-owned recovery or removal first. The adapter's private snapshot and receipt retain the inputs and rollback data needed for that operation after the live package changes.
5. Run `python scripts/verify.py` and any required native checks. Update both READMEs and the support matrix only for behavior checked against the current package. Keep installation, native discovery, actual invocation and behavior evidence separate.

The [2026-10-25 acceptance record](../evidence/optional-integrations-2026-10-25.md) remains a historical snapshot of the inputs and machine observed then. The [2026-10-26 local handoff](../evidence/optional-integrations-local-handoff-2026-10-26.md) records the later Hub-root native installation checks; neither record proves playback, wallpaper, Pet selection or visual approval. Private paths, credentials, raw transcripts, artwork, build outputs, installation snapshots and receipts remain in ignored local state.

## Azhou Agent Workbench

Workbench follows the Hub version from 3.0.0. On 2026-12-03, the native managers installed the archived `a212d2ca` candidate. The private receipt binds 10 Codex, 33 ZCode and 14 Antigravity installed files to that archive. [Version synchronization](releasing.md) and [Desktop verification](support-matrix.md#azhou-agent-workbench).

The 0.12.14 candidate authors its performance query and session panel in [the shared Workbench directory](../packages/azhou-agent-inspector/shared/). Its [build script](../packages/azhou-agent-inspector/scripts/build-shared.py) copies the query and the appropriate standard-library loader into each native plugin, then builds each panel from the shared template and that host's bridge. Regenerate after editing either input and run the build script with `--check` to detect drift. Each plugin manager installs a self-contained directory. Antigravity uses the existing Workbench artwork under the [same attribution and license](../packages/azhou-agent-inspector/plugins/antigravity/ARTWORK.md). Update the Hub manifest, all three native manifests, and the ZCode marketplace entry together for shared releases.

On 2026-12-02 the three native managers installed an earlier 0.12.14 candidate in temporary profiles. The private receipt binds source and installed file hashes. The [support matrix](support-matrix.md#azhou-agent-workbench) records which entry points were exercised.

Later on 2026-12-02, the three native managers updated the maintainer's existing user registrations to 0.12.14 from revision `43569760`. Codex and ZCode point to a durable local archive of the verified source revision. The private receipt preserves the 0.12.13 payloads and records source and installed file hashes. [User-profile verification](../evidence/azhou-agent-workbench-native-0.12.14-2026-12-02.md).

Antigravity subsequently updated to revision `b56db44b` in the same profile. All 14 input and runtime files matched the source archive. [Antigravity user-profile verification](../evidence/azhou-agent-workbench-native-0.12.14-2026-12-02.md#antigravity-desktop-2360).

On 2026-12-03, the three native managers registered or retained 0.12.14 in the existing macOS user profiles. A dated private receipt binds the merged revision `db493e69` to 10 Codex, 33 ZCode and 14 Antigravity installed files. All recorded hashes matched and all three registrations were enabled. The ZCode manager subsequently installed timing candidate `07107efb` from a durable archive. Dated private receipts bind all 33 installed files to the candidate and record separate real CLI and Desktop turns. The [support matrix](support-matrix.md#azhou-agent-workbench) identifies the revision used for each Desktop observation.

On 2026-12-02 the Antigravity native CLI registered the experimental 0.12.13 Workbench plugin in one user profile; its seven installed files matched the Hub candidate and its timing hook remained disabled. The plugin manager owns that installation. [Installation observation](../evidence/workbench-antigravity-install-2026-12-02.md); the private receipt retains the local paths and file hashes. Installation does not establish Desktop invocation or production acceptance.

Later the same day, the native CLI replaced that installation with the [default-enabled timing candidate](../evidence/workbench-antigravity-timing-2026-12-02.md). The private update receipt binds its source and installed files; the bounded synthetic CLI timing check does not establish Desktop invocation or Token metrics.

The native CLI subsequently replaced it with the [usage candidate](../evidence/workbench-antigravity-usage-2026-12-02.md). Its eight installed files matched the recorded Hub revision, and a synthetic Desktop invocation displayed timing, Token counts and average rate after reconnecting the Workbench MCP server. The plugin manager remains the installation owner; the private update receipt binds paths and hashes. This case does not establish every Desktop workflow.

The [2026-11-25 Codex Mac update receipt](../evidence/agent-inspector-codex-mac-2026-11-25.md) records the earlier 0.1.0 installation and its verification limits; it does not describe the current installation.

The [package notice](../packages/azhou-agent-inspector/NOTICE.md) records the pinned ZCode import, retained MIT notice, artwork terms and upstream update procedure. The Codex adapter is maintained in the Hub. Starting with 0.12.5, the Codex and ZCode Workbench adapters shared a plugin version. ZCode packages byte-identical copies of the Codex portrait and wallpaper for its independent native install. Starting in 0.12.4, the native dashboard reads those two fixed assets through its view bridge. The standalone dashboard serves them over its loopback HTTP routes. The [artwork record](../packages/azhou-agent-inspector/plugins/zcode/dashboard/ARTWORK.md) links to the original sources, license and conversion instructions. On 2026-11-25 the maintainer Mac used ZCode's bundled CLI to update its existing user-scope registration. ZCode owns that registration, the versioned cache and the local rate data. The install and rollback evidence stays in the local receipt.

On 2026-11-26, both native managers updated the existing user registrations from 0.12.7 to 0.12.9. The installed Workbench entry points were compared with the Hub source, and the prior cache payloads were retained in the local receipt. [Native desktop verification](support-matrix.md#azhou-agent-workbench).

On 2026-11-26, both native managers updated the existing Hub registrations from 0.12.9 to 0.12.10. The installed manifests and runtime entry points matched Hub revision `8d8b7f19`. The previous cache payloads remain in the private install receipt. [Workbench 0.12.10 verification](../evidence/azhou-agent-workbench-native-0.12.10-2026-11-26.md).

The 0.12.11 ZCode Context check used its own temporary native marketplace registration and versioned cache. The installed dashboard and extension matched the candidate source. The test registration was removed after the check, and the production 0.12.10 payload matched its pre-test bytes. [Context verification](support-matrix.md#azhou-agent-workbench).

On 2026-11-26, both native managers updated the existing Hub registrations from 0.12.11 to 0.12.12. The cached entry points matched Hub revision `cd7dad43`. After the ZCode restart, the desktop loaded the updated dashboard. [Native follow-up](../evidence/azhou-agent-workbench-native-0.12.12-2026-11-26.md).

On 2026-11-26, both native managers updated the existing Hub registrations to 0.12.13. The installed manifests and entry points matched Hub revision `81bb1538`. The private install record retains the previous payloads. [Workbench 0.12.13 verification](../evidence/azhou-agent-workbench-native-0.12.13-2026-11-26.md).

## Azhou Cursor Pendant

The standalone [macOS cursor pendant](../packages/azhou-cursor-pendant/README.md) is built from this repository. Its Swift code uses the root MIT license. The build bundles the [same Azhou idle, blink, and hug images as the web pendant](../site/assets/cursors/README.md). It renders the [original Azhou app icon](../assets/azhou/app-icon/source.png) at the sizes needed for the macOS bundle. The package includes the original [artwork license](../assets/azhou/LICENSE) and [notice](../assets/azhou/NOTICE.md). The animation follows the parameters selected for the [web pendant](design/azhou-cursor-pendant.md).
