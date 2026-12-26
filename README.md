# 🦊 Azhou AI Hub

![Azhou AI Hub — fox engineer orchestrating glowing skill cards](assets/site/og-hero-turbo-4k.png)

Give your agent a skill to draw diagrams, explain complex ideas, or review code. Install the skills you need one at a time. The Azhou Source Library collects official AI articles. Each entry links to the publisher and shows approved translations, Azhou’s essays, and official video links when available.

[简体中文](README.zh-CN.md) · [Find skills](https://tefuirnever.github.io/azhou-ai-hub/skills/) · [Install Ask Azhou](#install-ask-azhou) · [Browse the Source Library](https://tefuirnever.github.io/azhou-ai-hub/library/)

[Choose your host](docs/installation.md#choose-your-agent-host): ChatGPT Desktop, ZCode, Antigravity Desktop (experimental), and Pi (limited). Start with the host's latest official stable release. The [support matrix](docs/support-matrix.md) shows which capabilities and versions have been verified. ChatGPT Desktop uses the Codex engine; CLI checks alone do not verify its UI. Upgrading an existing installation? Check the [upgrade and uninstall steps](docs/installation.md#upgrade-or-uninstall) first.

Official website support is limited to Google Chrome and Safari on desktop. See [website compatibility](docs/support-matrix.md#website).

For macOS and Windows CLI, CI, and desktop-host coverage, see the [operating system support matrix](docs/support-matrix.md#operating-system-support-deterministic-gate). On Windows, checkout setup defaults to a standalone copy; macOS and Linux still default to a live link. The [managed checkout lifecycle](docs/foundations.md#managed-checkout-lifecycle-explicit-opt-in) documents receipt recovery for partial uninstalls; [Windows copy recovery](docs/installation.md#windows-notes) explains how to handle uncertain staging cleanup without retrying blindly. On macOS a reboot can change a volume's device number. A managed receipt stays valid when the installed object's inode, mode and package digest still match it, and an uninstall record kept from before the reboot is still recognised. Session Insights lists its [Windows private output requirements](skills/super-session-insights/references/reflection-contract.md#output-security-by-platform).

https://github.com/user-attachments/assets/4f126787-9da4-44d1-8968-7b122eda2efa

## Install Ask Azhou

Start with Ask Azhou if you are unsure which skill to use. It gives you one recommendation, why it fits, and the next step. It does not record unmatched requests.

### Let your agent install

Open an agent session in your project and paste this install prompt. Your agent checks whether it can already find Ask Azhou before installing it.

> Follow https://github.com/TeFuirnever/azhou-ai-hub/blob/main/docs/installation.md#install-with-an-agent to install only super-ask-azhou in this project and check that this host discovers it.

<details>
<summary>Install manually</summary>

[Choose your agent host](docs/installation.md#choose-your-agent-host). On macOS, use [Hub Doctor to check project discovery](docs/foundations.md#pi-project-skill-discovery). [Pi 1.11.0 acceptance](evidence/pi-native-skills-acceptance-2026-12-22.md) verified project installation, discovery, and explicit slash expansion for all 25 canonical Skills using a loopback fixture. It did not verify model tasks or automatic selection. The separate [Pi review package](packages/super-agent-cast/README.md) is opt-in with text review and experimental isolated macOS snapshot review, explanation and build. See [package-manager install](docs/installation.md#package-manager-install) for Skills CLI, or install from a checkout with a [manual copy](docs/installation.md#manual-copy) or [development symlink](docs/installation.md#development-symlink).

An [experimental Antigravity Desktop project route](docs/installation.md#try-antigravity-desktop) can install individual Skills or both Hub Skill and Agent Rules Book catalogs. Selected Desktop and CLI cases have been exercised, but the host is not yet supported for production; see the [module-level observations](evidence/antigravity-recon-2026-12-01.md#module-level-observations). Session Insights reports Antigravity session statistics as unsupported. pstack, hooks and Azhou Agent Workbench are not installed by this route. Separate plugin and hook candidates are under development; selected CLI and Desktop cases exercised pstack subagent dispatch and Workbench timing and refresh. The Workbench candidate enables timing by default. Users can opt in to transcript-based Token counts and model invocation averages. An earlier revision exercised one installed Desktop usage path in the [bounded usage checks](evidence/workbench-antigravity-usage-2026-12-02.md). Full workflow and installation acceptance remains open. Browser-dependent workflows may require host permission. Checkout copy installation requires a filesystem with atomic no-replace rename support.

Check the [Excalidraw runtime requirements](skills/super-excalidraw-diagram/references/setup.md#runtime-requirements) before rendering or exporting.

### First install in Codex

If an agent is installing the Skill for you, use the [project-only agent instructions](docs/installation.md#install-with-an-agent). They keep the install in the current project and leave `.gitignore` unchanged.

Sign in to Codex. Run this from your project with Node.js 22.20 or later, then confirm the project install when prompted: keep **Project** as the scope and answer **Yes**. The installer then asks whether to add the third-party `find-skills` skill to all your projects; choose **No** unless you want it.

~~~bash
npx skills add https://tefuirnever.github.io/azhou-ai-hub/downloads/super-ask-azhou.tgz --agent codex
~~~

</details>

<a name="try-it-in-codex"></a>

### Try Ask Azhou

Open a new chat in the same project. Ask your agent to use `super-ask-azhou` for the question below. In Codex, paste the example as written. Ask Azhou should recommend `super-archify`.

> `$super-ask-azhou` I have a Mermaid diagram and want to turn it into an interactive architecture diagram. Which Hub Skill should I use?

[Install Archify](https://tefuirnever.github.io/azhou-ai-hub/skills/#super-archify) · [Code Analysis guide](skills/super-archify/modules/code-analysis/README.md) · [Find an installed skill](docs/installation.md#check-that-your-host-finds-the-skill) · [Check before updating or uninstalling](docs/installation.md#upgrade-or-uninstall)

## Skills

[Search skills by task](https://tefuirnever.github.io/azhou-ai-hub/skills/) or start with a [worked example](#worked-examples).
Read a skill guide on the site and return to the same search, even after switching languages.

<details>
<summary>All 25 installable packages</summary>

| Skill | What it helps you do |
|---|---|
| [Azhou Info](skills/super-azhou-info/SKILL.md) | Check this Hub checkout's Git revision, runtime and support information. |
| [Azhou Doctor](skills/super-azhou-doctor/SKILL.md) | Find out why a local Hub installation is not working, without modifying it. |
| [Azhou Setup](skills/super-azhou-setup/SKILL.md) | Plan, install, update, or remove a skill from a local Hub checkout. |
| [Azhou Verify](skills/super-azhou-verify/SKILL.md) | Run the full repository verification suite. |
| [Super Repo Pedant](skills/super-repo-pedant/SKILL.md) | Audit docs, rules, and handoff notes with all audit records outside the reviewed repository. |
| [Excalidraw Diagram](skills/super-excalidraw-diagram/SKILL.md) | Draw or convert diagrams offline and export SVG or PNG. Mermaid state, class, ER and other supported diagrams become editable elements; types such as pie stay embedded images. |
| [Eli5](skills/super-eli5/SKILL.md) | Explain a difficult idea with a self-contained HTML visual. |
| [Ask Azhou](skills/super-ask-azhou/SKILL.md) | Describe your task and get a skill recommendation. |
| [Arch Doc](skills/super-arch-doc/SKILL.md) | Draft or review an architecture document using upstream sources; scaffolds use the requested title and refuse existing output paths. |
| [Session Insights](skills/super-session-insights/SKILL.md) | Summarize usage in authorized local agent sessions, with an [opt-in Pi v3 linear snapshot preview](skills/super-session-insights/references/report-contract.md#pi-v3-opt-in) that requires an explicit store root. Verified with synthetic sessions only. |
| [ASD-STE100](skills/super-asd-ste100/SKILL.md) | Rewrite agent instructions in controlled English using ASD-STE100 rules. |
| [Archify](skills/super-archify/SKILL.md) | Turn a system, plan, or codebase into an interactive HTML map with Archify v3.3.5. Add an local review pack for a PR diff with the dry-run PR entry. |
| [Lavish](skills/super-lavish/SKILL.md) | Make agent output reviewable in HTML and send annotations back. Local review uses loopback. |
| [Imagegen](skills/super-imagegen/SKILL.md) | Use the installed private azhou-imagegen skill to generate plain images without a reference and deliver prompt- and path-free export copies, or to run prepared candidate requests. |
| [Super Margin Sieve](skills/super-margin-sieve/SKILL.md) | Audit source-code comments, preserve durable decisions in ADRs, and prevent comment debt with a ratchet. |
| [Super Ink Scale](skills/super-ink-scale/SKILL.md) | Audit agent-facing instructions, enforce rules with code, and test which prose earns its context. |
| [Super Agent Cast](skills/super-agent-cast/SKILL.md) | Ask a second agent for a plan, review or bounded task through an authorized host route. |
| [Super Maker’s Mark](skills/super-makers-mark/SKILL.md) | Add an optional, reversible attribution footer to a Markdown document or PR draft; used at creation for approved agent-authored Hub PRs. |
| [Super Sounding Line](skills/super-sounding-line/SKILL.md) | Rewrite a task around expert practice, primary evidence, concrete methods, and independent proof without growing the scope. |
| [Rederive](skills/super-rederive/SKILL.md) | Understand a codebase by working through how its design could be derived. |
| [i-have-adhd](skills/super-i-have-adhd/SKILL.md) | Put the next action first and give ADHD readers fewer steps at once. |
| [Gh Axi](skills/super-gh-axi/SKILL.md) | Use an agent-oriented CLI for GitHub operations, including bounded CI log reads. |
| [Diagram Design](skills/super-diagram-design/SKILL.md) | Design HTML or SVG diagrams, or import draw.io, Mermaid, Excalidraw, and PlantUML. |
| [Frontend Design](skills/super-frontend-design/SKILL.md) | Choose and review a visual direction for a new or redesigned interface. |
| [Brainstorming](skills/super-brainstorming/SKILL.md) | Explore an idea and agree on the design before building it. The browser companion records clicked and explicit choices. |

</details>

Repo Pedant's [evolution safeguards](skills/super-repo-pedant/references/evolution-contract.md) stop identity-dependent actions when Git configuration changes the project identity, reject foreign identities in local state for global proposals, and stop proposals if explicitly included signal files are unavailable. Current signals require privacy and authorization classifications and known fields; legacy rows may omit the classifications. Invalid rows count as parse errors and remain in the live batch during archive. Project, session, and evidence digests retain the runtime's 16–64 hexadecimal character range.

### Worked examples

- [Draw a login sequence](docs/demos/super-excalidraw-diagram.md) and get an editable file and PNG.
- [Draft an architecture document](docs/demos/super-arch-doc.md) from upstream sources.
- [Check a repository before handoff](docs/demos/super-repo-pedant.md) and see what still needs attention.

## Agent Rules Books

Use engineering books to guide design, refactoring, and reviews. Install the rule in the workspace where you want to use it. [Browse the 14 rules](docs/agent-rules-books.md) · [Install a rule](docs/installation.md#install-agent-rules-books)

<details>
<summary>Install a single rule manually in Codex</summary>

~~~bash
npx skills add https://tefuirnever.github.io/azhou-ai-hub/downloads/refactoring.tgz --agent codex
~~~

The installer asks whether to add the third-party `find-skills` skill to all your projects; choose **No** unless you want it.

</details>

## Integrations

- [Super Workbench](packages/azhou-agent-inspector/README.md) shows turn metrics in ChatGPT Desktop, ZCode, and trusted Pi projects.
- [Super Engineering Kit](docs/super-engineering-kit.md) combines the three engineering components in a native build candidate for the Codex engine, a 32-Skill ZCode CLI marketplace candidate, a 63-Skill native package candidate for Pi, and an experimental 52-Skill Antigravity native plugin candidate verified through the CLI only. ZCode, Pi and Antigravity add no reviewer roles, dispatch, hooks, or MCP servers. Antigravity Desktop invocation is not verified; existing standalone installs stay unchanged.
- [Super Agent Cast for Pi](packages/super-agent-cast/README.md) is a separate, disabled-by-default package. In a trusted project, explicitly select an exact worker route through a role sheet: the text reviewer (`/azhou-cast`) receives only the approved brief, while the experimental macOS native reviewer (`/azhou-cast-native`) reads only approved inline snapshots, the experimental native explainer (`/azhou-cast-explain`) returns unverified source-cited explanations with no history access, the experimental native builder (`/azhou-cast-build`) returns bounded approved artifact previews without applying them, and the experimental ordered cross judge (`/azhou-cast-cross-judge`) compares two approved snapshots against a rubric using a separately selected exact non-reasoning route and at most four requests. Use `/azhou-cast-check` to inspect exact role/route eligibility without a model request; this does not check the launcher or live credentials. Native roles require reviewed runtime-tree and sandbox-launcher pins; the parent can make at most five reviewer/explainer or nine builder requests to the selected provider/model and incur charges. No automatic or general independent dispatch is enabled. The native reviewer and explainer offer snapshot reading only while approved sources remain, then answer without tools. The explainer explicitly requires one read per response and rejects batches with bounded tool-shape reason codes; a real three-source Flash explanation remains unverified. Failed requests show bounded reason codes, never raw provider error details. The exact declared GLM-5.3-Flash Messages-compatible route may use only a canonical numeric loopback endpoint, without fallback or redirect; the selected proxy remains trusted, and Claude support stays retired.
- [Azhou mouse cursors](assets/cursors/azhou-double-hug/README.md) are a standalone Mousecape theme for macOS with a hand-shaped link cursor.
- [Azhou Cursor Pendant](packages/azhou-cursor-pendant/README.md) follows the mouse across macOS apps. It blinks when the mouse rests and hugs its tail when you release a drag. Build the experimental app locally from the repository.

<details>
<summary>Integration support details</summary>

| Entry | Package | Current support |
|---|---|---|
| `azhou-agent-inspector` | [Super Workbench](packages/azhou-agent-inspector/README.md) | The ChatGPT Desktop panel and ZCode composer show turn metrics; ZCode expands session history and resources in the same panel. [Install the native Pi package](packages/azhou-agent-inspector/README.md#pi-terminal-workbench) to see turn metrics below the editor in a trusted project. Verified with Pi 1.11.0 on macOS and simulated usage, not a live provider. The Antigravity panel remains experimental. [Verification by version](docs/support-matrix.md#azhou-agent-workbench). |
| `pstack` | [pstack-agent-harness](packages/pstack-agent-harness/README.md) | `pstack-azhouzhou` 0.15.51 **candidate**: a native Codex plugin and a ZCode plugin with bundled skills. Dated evidence and limits: [support matrix](docs/support-matrix.md#optional-integrations). |
| `agent-compatibility` | [Agent Compatibility pilot](packages/agent-compatibility/README.md) | Pinned upstream scanner and four-role repository checks. Project and user-scoped native plugin layouts for ZCode, Codex and experimental Antigravity; Codex personal roles are installed separately. |
| `super-engineering-kit` | [Super Engineering Kit](docs/super-engineering-kit.md) | Native build candidates: combined Codex plugin, 32-Skill ZCode CLI marketplace, 63-Skill Pi package, and experimental Antigravity plugin with 52 Skill names verified by native CLI registration and removal. ZCode, Pi and Antigravity add no roles or dispatch; no package registers hooks or MCP servers. Antigravity Desktop invocation is unverified. |
| `super-agent-cast` | [Super Agent Cast for Pi](packages/super-agent-cast/README.md) | Optional text reviewer and experimental macOS isolated snapshot reviewer, explainer and builder previews; native Pi 1.11.0 installation, commands and denied cases verified with synthetic loopback evidence only. No live provider or general independent dispatch claim. |
| `cursor-toolkit` | [Cursor Engineering Toolkit](packages/cursor-toolkit/README.md) | Pinned Thermos, CLI design guidance and selected Team Kit verification workflows. Host packages are a candidate; see the [ZCode read-only memory boundary](packages/cursor-toolkit/README.md#zcode-read-only-reviews). [Browser checks](evidence/cursor-toolkit-followup-2026-12-12.md) cover PR diffs on four hosts. |

</details>

<a name="retired-surfaces"></a>

## Project

- [Install and maintain skills](docs/installation.md) · [Get help or report a bug](SUPPORT.md) · [Check a skill by agent host](docs/skill-platform-view.md)
- [Documentation index](docs/README.md) · [Skill Standard](docs/skill-standard.md) · [Contribute](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)
- [Verification basis](docs/skill-evidence.md) · [Security](SECURITY.md) · [Retired tools](docs/architecture.md#retired-surfaces)

<details>
<summary>Developer commands (Foundation CLI)</summary>

Each adapter delegates to the checkout's zero-dependency Foundation CLI, so the commands below run from a clone of this repository — the checkout-assisted route, distinct from the package-manager installs above ([checkout-assisted setup](docs/installation.md#checkout-assisted-setup)). [Codex discovery](docs/installation.md#check-codex-discovery) · [Foundation CLI contract](docs/foundations.md)

| Agent Skill | CLI authority | Change boundary |
|---|---|---|
| `super-azhou-info` | `info`, `version` | Read-only project, runtime, Git revision and dirty-state facts. |
| `super-azhou-doctor` | `doctor` | Read-only repository, install-target and host diagnostics. An old name alone does not establish install ownership. The optional Treehouse lease probe reads a recorded lease and Git registration without repairing pool state; see [Treehouse diagnostics](docs/foundations.md#treehouse-diagnostics). With `--verify`, the verification subprocess has a 10-minute deadline and reports the last output line if available. |
| `super-azhou-setup` | `setup`, `repair`, `migrate`, `uninstall` | Dry-run first. Setup binds apply to the reviewed plan. Repair, migrate and uninstall require a managed receipt and recheck current state when applied. Managed receipt publication and uninstall recording require filesystem hard-link support on POSIX. |
| `super-azhou-verify` | `verify` | Runs the reproducible public repository-integrity gate: a Foundation setup JSON result captured in the gate output makes the verdict red when it is malformed, truncated, or records a status other than `pass` or `dry_run`. |

~~~bash
python scripts/azhou_hub.py info --json
python scripts/azhou_hub.py version --json
python scripts/azhou_hub.py doctor --json
python scripts/azhou_hub.py setup --skill super-repo-pedant --target /absolute/path/to/harness/skills --json
python scripts/azhou_hub.py verify
~~~

Repository verification uses the pinned comment lexer from the [contributor setup](CONTRIBUTING.md#start).

See the [complete deterministic test suite](docs/foundations.md#commands) and [verification basis](docs/skill-evidence.md).

</details>

## License

Azhou-maintained code: [MIT](LICENSE). Azhou artwork: [CC BY-NC-ND 4.0](assets/azhou/NOTICE.md). Name, logo and character: [TRADEMARKS.md](TRADEMARKS.md). Third-party components retain their own notices and licenses: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
