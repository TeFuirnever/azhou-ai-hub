# Installation

Use the [Ask Azhou install prompt](../README.md#let-your-agent-install) to let your agent install and check the skill in the project you have open.

- [Install manually](#choose-your-agent-host).
- [Find a skill your agent cannot see](#check-that-your-host-finds-the-skill).
- [Update or uninstall a skill](#upgrade-or-uninstall).

## Choose your agent host

Start with the latest official stable release of your host. The support matrix records what was verified on each version; updating the host does not expand that coverage. These routes install individual Hub Skills. ZCode uses a local clone of Azhou AI Hub for the routes shown here. Use the skill directory your agent host scans and check discovery after installation.

| Host | Where to start |
|---|---|
| ChatGPT Desktop | Follow [the Codex engine walkthrough](#first-install-in-codex) in the same project. Confirm discovery in Desktop; a CLI check alone is not enough. |
| ZCode | Use [checkout-assisted setup](#checkout-assisted-setup) with the project's `.agents/skills/` root. See the [ZCode discovery and load receipt](../evidence/canonical-skill-load-zcode-2026-12-08.md) (and historical [2026-09-02 receipt](../evidence/canonical-skill-load-zcode-2026-09-02.md)) for the tested versions, package coverage, and limits. |
| Antigravity Desktop | [Try the candidate project route](#try-antigravity-desktop). This host is still under evaluation and is not a supported production route. |
| Pi | Limited project support on macOS. [Check project Skill discovery with Doctor](foundations.md#pi-project-skill-discovery); [try Super Agent Cast handoff](#use-pi-for-super-agent-cast). |

See the [support matrix](support-matrix.md) for the evidence and limits of each route. Claude support has ended. Existing installations are not removed automatically. Use the matching prior release and its ownership-checked uninstall procedure for any previously managed copies. Host support is limited to the documented routes. The unified component installer has a [Codex engine route](#install-hub-components-in-codex) and an experimental Antigravity Desktop route below.

## Use Pi for Super Agent Cast

On macOS, use the Hub [checkout installer](#checkout-assisted-setup) to copy only `super-agent-cast` into the destination project's `.agents/skills`. Start Pi in that project and review the trust prompt. With trust declined, Pi does not expose the project Skill.

Ask for a second opinion with `/skill:super-agent-cast` and name the reviewer. Use only approved material. Without an authorized named route, the result is a brief you can hand off, not a completed dispatch. The Skill itself installs no runtime, MCP server, provider or credential. For a deliberately enabled reviewer, see the [optional native Pi package](../packages/super-agent-cast/README.md). The optional text reviewer and experimental macOS isolated snapshot reviewer/builder use explicit approved routes; the builder returns a preview without applying it to the project. Other Pi requests still return a handoff.

## Try Antigravity Desktop

This experimental route installs project-scoped Skills. A local test used Hub Setup to install `super-i-have-adhd` and App 2.36.0 to invoke it. The [dated open checks](../evidence/antigravity-recon-2026-12-01.md#open-work) include its stop-event protocol, Ask Azhou, hooks, and session reporting. For the separate native Workbench plugin, follow the [package installation guide](../packages/azhou-agent-inspector/README.md).

In one App 2.36.0 test, the terminal sandbox blocked the Chrome inspection required by `super-archify` after its other artifact checks passed. A blocked browser check is a hold, not a verified diagram; use the host's permission flow if that access is appropriate for the task.

In a terminal, enter a local Hub checkout. Set `SKILLS_HOME` to `.agents/skills` inside the same project that you open in Antigravity Desktop. The example installs only the tested Skill as a managed copy. To try another Skill, replace `SKILL` with its canonical name and check that package's prerequisites; the example does not establish its Desktop behavior. Python 3.11 or later is required.

~~~bash
SKILL=super-i-have-adhd
SKILLS_HOME="/absolute/path/to/your/project/.agents/skills"
mkdir -p "$SKILLS_HOME"
python scripts/azhou_hub.py setup --managed --skill "$SKILL" --target "$SKILLS_HOME" --mode copy --json
~~~

Review the preview, including its source, destination and `planId`. If it reports that the managed copy is already current, no apply is needed. Otherwise replace `<reviewed-planId>` with the preview's value, apply the same plan, and check the installed bytes and receipt:

~~~bash
python scripts/azhou_hub.py setup --managed --skill "$SKILL" --target "$SKILLS_HOME" --mode copy --apply --plan-id '<reviewed-planId>' --json
python scripts/azhou_hub.py doctor --skill "$SKILL" --target "$SKILLS_HOME" --json
~~~

Open a new Antigravity Desktop conversation in that project, type `/super-i-have-adhd`, and select the Skill from the picker. Ask it to break a small task into steps. A name in the picker alone does not prove which copy is loaded when the same Skill also exists in another scope; check the path of the file the host reads when available. Doctor checks the files and receipt, not Desktop discovery or invocation.

If Setup reports a conflicting or unowned destination, stop and inspect that copy instead of replacing it. Keep the managed receipt shown in the preview for [repair, migration, or uninstall](#upgrade-or-uninstall). This route does not install hooks, pstack, or the Workbench.

To try all Hub Skills and Agent Rules Books together, preview the project installer from the Hub checkout:

~~~bash
python scripts/azhou_hub.py install --host antigravity-desktop \
  --component hub-skills agent-rules-books --workspace "/absolute/path/to/your/project" --dry-run
~~~

Review the destinations and remove `--dry-run` to apply. The installer asks for confirmation when copies are needed; if all selected copies already match, it exits without prompting. It copies both catalogs into the project's `.agents/skills/`, reuses matching copies, and stops on conflicts. Publishing a new copy requires an atomic no-replace rename; if the platform or filesystem cannot provide one, the operation fails instead of replacing an unexpected destination. This requirement also applies to Setup and copy-based repair. The bulk installer does not create managed receipts; use the single-Skill Setup route above when you need receipt-owned repair, migration, or uninstall. The Antigravity target rejects `--all`, pstack, and Codex-only options. It does not install hooks or the Workbench, and its file-copy result does not establish Desktop invocation for every package.

## Install with an agent

Use this procedure to install one named Hub Skill in the project the user has open.

If you need a managed receipt, use [checkout-assisted setup](#checkout-assisted-setup) instead of the package manager. Run `setup --managed` with exactly one `--skill` per plan. Preview, review and apply each plan separately. There is no bulk managed install: `install --component hub-skills` makes unmanaged project copies.

1. Identify the active agent host and project directory. If either is unclear, ask before changing files. If you cannot inspect or write to the project, give the user the relevant steps from the host guide.
2. Check whether the host already discovers the requested Skill and whether the project's skill directory already holds a same-named copy. If either is true, do not install: report the installation scope, the copy's path and how it differs from the published package, and leave it intact. Reuse that copy only after confirming that the host loads it.
3. If the Skill is missing and step 2 found no copy, use the matching [host route](#choose-your-agent-host). Install only the requested Skill from [Azhou AI Hub](https://github.com/TeFuirnever/azhou-ai-hub) in this project. In Codex, run this non-interactive form from the project directory. This example pins Skills CLI 1.11.0 so the project scope can be set explicitly.

   ~~~bash
   npx skills@1.11.0 add https://tefuirnever.github.io/azhou-ai-hub/downloads/<package-name>.tgz --agent codex --project --no-gitignore -y
   ~~~

   `--project` overrides a configured user-wide default, and `--no-gitignore` leaves `.gitignore` alone. `-y` can replace a same-named copy without asking, so do not skip the check in step 2. The command writes the Skill into the project's `.agents/skills/` and updates the project's `skills-lock.json` when lockfile writing is enabled. Before running it, resolve the real path of the skills directory, or of the nearest existing directory above it, and of `skills-lock.json` if it exists, following symbolic links, and run it only when both resolve inside the project directory: a linked file or directory takes the write outside the project, where every project sharing it is changed. For `super-excalidraw-diagram`, apply the size overrides in [Package-manager install](#package-manager-install) to this command, keeping both scope and `.gitignore` flags. Keep existing installations, plugins, and host settings intact. For a Foundation Skill (`super-azhou-*`), locate a local Hub checkout before installing. Report the checkout path so the user can provide it when running the skill in their current project. If you cannot locate a checkout, ask for its path. For `super-imagegen`, verify the private `azhou-imagegen` prerequisite before installing. If the host has no confirmed project route, explain the limitation and ask before changing scope.
4. Verify that the host discovers the installed Skill. Report the destination and verification result. If discovery needs a fresh session or cannot be checked, say so and give the next step.

## First install in Codex

Use Ask Azhou to choose a Hub Skill for a task. Before starting, sign in to Codex and open a terminal in the folder you normally open as a Codex project. You need internet access for installation and Node.js with `npx`. Skills CLI 1.10.1, used to verify the installation step below, requires Node.js 22.20 or later.

1. **Install in this project.** Run the following in the terminal and confirm the installation: keep **Project** as the scope and answer **Yes**. The installer then asks whether to add the third-party `find-skills` skill to all your projects; choose **No** unless you want it. It shows where it put Ask Azhou.

   ~~~bash
   npx skills add https://tefuirnever.github.io/azhou-ai-hub/downloads/super-ask-azhou.tgz --agent codex
   ~~~

   This command downloads the Ask Azhou package from the Hub website and installs it in the current project. Add `--global` on the first install if you want a user-wide copy instead. For later updates and removal, use the scope you installed into.

2. **Try Ask Azhou.** Open a new Codex chat in the same project. Type `$super-ask-azhou` and check that Codex offers the skill, then enter the following question.

   > `$super-ask-azhou` I have a Mermaid diagram and want to turn it into an interactive architecture diagram. Which Hub Skill should I use?

   The expected recommendation is `super-archify` for an interactive HTML diagram. Install the recommended Skill separately when you want to run it.

## Check that your host finds the skill

Open a new agent session in the same project and use the host's skill list or picker. Look for the requested skill by its package name. Check the reported path and scope before calling it. A copied file is only installation evidence until the host discovers it.

If you cannot find the skill, [check the host's configured project root](#choose-your-agent-host). For Codex, use the check below. For other hosts, check that the installed skill directory contains `SKILL.md` under the [root your host uses](#choose-your-agent-host). Then look for it in a fresh session using the host’s discovery tools.

### If Codex cannot find Ask Azhou

Run this from the same project.

~~~bash
npx skills list --agent codex
~~~

Add `--global` for a user-wide install. If `super-ask-azhou` is absent, check the terminal folder and the installation output. If it is listed, compare the displayed scope and path with the project open in Codex, then try the question in a fresh chat.

## Install Hub components in Codex

Keep a checkout of Azhou AI Hub as the installation source. Use Python 3.11 or later and, when selecting pstack, a Codex CLI that supports native plugin management. Run the command in the project where you want to use the components. Replace the script path with the path in your Hub checkout.

~~~bash
python /path/to/azhou-ai-hub/scripts/azhou_hub.py install --all
~~~

Use `--component hub-skills agent-rules-books` in place of `--all` to select those two components. The available choices are `hub-skills`, `pstack` and `agent-rules-books`. Use `--workspace /path/to/project` to select another existing project directory. When prompted, review the paths and plan, then enter `y` to install. If you selected only skills and all copies already match, the command reports that no files changed and exits. Add `--dry-run` to exit after the preview.

The installer copies Hub Skills and Agent Rules Books into the project's `.agents/skills/` directory. pstack uses the native Codex plugin manager and a dedicated home at `.azhou/hub/targets/pstack` in that project. Use the printed command to start a terminal Codex session with that home. pstack is available on demand in that session, with SessionStart auto-routing off. The ChatGPT desktop app selects its own Codex home when the app process starts. Use `--codex-bin` or `--codex-home` to select a different executable or dedicated target explicitly.

If either component plan is blocked, resolve the reported conflict before retrying. If pstack fails after the skill copies have completed, the copies remain available. Resolve the pstack error and repeat the same selection. Matching skill copies are reused. For other pstack hosts and ongoing plugin management, see the [native integration guide](integrations.md#pstack-local-source-to-native-plugin).

## Optional external integrations

The existing Skill installation paths below remain independent. For the optional pstack integration, start with `python scripts/azhou_hub.py integrations list --json` and follow the [integration runbook](integrations.md). These operations have distinct native ownership and source locks; the Skill package manager and Foundation Skill installer must not manage their targets.

## Install or update when a task needs it

If Ask Azhou is missing from a project, [choose the installation route for your agent host](#choose-your-agent-host). A recommendation can point to the missing skill and its installation route when it helps complete the task. Offer an update when you can verify that the active skill is older and the newer revision fixes a relevant problem, adds a capability the user needs, or addresses a security or compatibility issue. Check the installed skill and its source before making that suggestion. A newer Hub release by itself is insufficient because releases can change other packages. Use the installation method that owns the active copy.

## Install Agent Rules Books

In the project where you want to use the rule, choose a name from the [Agent Rules Books catalog](agent-rules-books.md). Run the command in that project's directory, using Node.js and npm. Confirm the project install as in the [first install](#first-install-in-codex). The installer asks whether to add the third-party `find-skills` skill to all your projects; choose **No** unless you want it.

~~~bash
npx skills add https://tefuirnever.github.io/azhou-ai-hub/downloads/refactoring.tgz --agent codex
~~~

Open a new Codex session in the same project and look for `$refactoring`. Use `npx skills list --agent codex` to confirm the installed name and scope if the skill is missing. The archive follows Hub's default branch; [verify a copy against the published digest](#verify-what-you-installed). To pin a Hub revision, install from the repository source with its full commit hash: `npx skills add TeFuirnever/azhou-ai-hub@<full-commit-hash> --full-depth --skill refactoring --agent codex`. That downloads a full repository snapshot and can take minutes on a slow network; if it runs past Skills CLI's five-minute limit, 1.10.1 reports `[SKILLS_GIT_CLONE_FAILED]` with `Remote branch … not found`. Retry on a faster network, put `SKILLS_CLONE_TIMEOUT_MS=900000` in front of the command, or install the `.tgz` and verify it against the published digest. For an existing Skills CLI install, use its [current scope when you update or remove it](#upgrade-or-uninstall).

## Package-manager install

Find the package name in the [skill catalog](https://tefuirnever.github.io/azhou-ai-hub/skills/). Select **Search** or press Enter to apply your query. Open a skill guide to read its original text. When you return in the same tab, even after a language switch, the catalog restores your applied search and filter, any unsubmitted edits, and keyboard focus on the guide link.

The four `super-azhou-*` skills require a local Hub checkout to run. `super-imagegen` requires the private `azhou-imagegen` skill. In a terminal opened in your agent's project folder, run this example with the chosen package name.

~~~bash
npx skills add https://tefuirnever.github.io/azhou-ai-hub/downloads/super-archify.tgz --agent codex
~~~

This example installs Archify (`super-archify`) for Codex in the current project. Confirm the project install as in the [first install](#first-install-in-codex). The installer asks whether to add the third-party `find-skills` skill to all your projects; choose **No** unless you want it. For another host, follow its [installation route](#choose-your-agent-host). Use the original scope when updating. The website builds each archive from its current default branch commit, so [verify the installed copy](#verify-what-you-installed) when you need to confirm a revision.

Skills CLI turns down a download larger than 10 MB and an archive that extracts to more than 25 MB. `super-excalidraw-diagram` is about 26 MB, so the [skill catalog](https://tefuirnever.github.io/azhou-ai-hub/skills/#super-excalidraw-diagram) and this guide put two size overrides in front of its command:

~~~bash
SKILLS_DOWNLOAD_MAX_BYTES=40000000 SKILLS_EXTRACT_MAX_BYTES=40000000 npx skills add https://tefuirnever.github.io/azhou-ai-hub/downloads/super-excalidraw-diagram.tgz --agent codex
~~~

The overrides apply to the one command they are written in front of. Skills CLI checks the limits again whenever a command downloads the package, so `npx skills check` and `npx skills update --project` need the same two values for this package; see [Check a Skills CLI install](#check-a-skills-cli-install) and [Update or remove a Skills CLI install](#update-or-remove-a-skills-cli-install). PowerShell does not take the prefix: set `SKILLS_DOWNLOAD_MAX_BYTES=40000000` and `SKILLS_EXTRACT_MAX_BYTES=40000000` in the environment first, then run the command without them.

Skills CLI 1.10.1 stops an archive download that is still running after 30 seconds, and no setting extends it. On a slow link, `add`, `check` and `update` for this package fail with `The operation was aborted due to timeout`. Retry on a faster network, or install from the repository source with a larger `SKILLS_CLONE_TIMEOUT_MS`, as the [Install Agent Rules Books](#install-agent-rules-books) section does.

## Alternate installer

If you cannot download the Ask Azhou archive from the Hub website, use Codex's bundled skill installer to install Ask Azhou from GitHub. Run this from your Codex project directory with your system's Python command.

~~~bash
python "${CODEX_HOME:-$HOME/.codex}/skills/.system/skill-installer/scripts/install-skill-from-github.py" --repo TeFuirnever/azhou-ai-hub --path skills/super-ask-azhou --method git --dest "$PWD/.agents/skills"
~~~

Open a new chat in the project and [try Ask Azhou](#first-install-in-codex). The installer stops if the destination already exists. To install a different skill, find its package name in the [skill catalog](https://tefuirnever.github.io/azhou-ai-hub/skills/) and replace `skills/super-ask-azhou` with `skills/<package-name>`.

## Verify what you installed

The Hub website builds every download archive from its current default branch commit, and package-manager installs carry no repository receipt, so verify the installed content against the archive instead of trusting the install step.

**Archive comparison (works on every host).** Download the archive and the published digest list, confirm that they match, then compare the extracted package with the installed copy. Run the comparison in a POSIX shell, such as Git Bash on Windows.

~~~bash
(
  NAME=super-ask-azhou
  SKILLS_HOME=/absolute/path/to/installed/skills
  WORK=$(mktemp -d) || exit 1
  trap 'rm -rf "$WORK"' EXIT
  cd "$WORK" &&
    curl -fsSLO https://tefuirnever.github.io/azhou-ai-hub/downloads/manifest.sha256 &&
    curl -fsSLO "https://tefuirnever.github.io/azhou-ai-hub/downloads/$NAME.tgz" &&
    grep " $NAME.tgz$" manifest.sha256 |
      if command -v sha256sum >/dev/null 2>&1; then sha256sum -c -; else shasum -a 256 -c -; fi &&
    tar -xzf "$NAME.tgz" &&
    diff -r "skills/$NAME" "$SKILLS_HOME/$NAME" && echo identical
)
~~~

Set `NAME` to the installed package name and `SKILLS_HOME` to its parent directory (the destination shown by the package manager). For an Agent Rules Book, replace `skills/$NAME` with `packages/agent-rules-books/skills/$NAME`. The comparison reports changed and extra files.

**Receipt-backed verification (managed checkout-assisted installs).** For checkout-assisted installs, `setup --apply` writes a managed receipt only when you specify `--managed`; ordinary setup does not. Set `SKILL` to the installed package name and `SKILLS_HOME` to its parent directory, then check the skill and any managed receipts in the target:

~~~bash
SKILL=super-ask-azhou
SKILLS_HOME=/absolute/path/to/installed/skills
python scripts/azhou_hub.py doctor --skill "$SKILL" --target "$SKILLS_HOME" --json
~~~

For a managed receipt, `doctor` fails closed when the source, target or installed content has drifted. If it reports no checkout-managed receipts, a matching installed skill alone does not establish managed ownership. The receipt integrity digest detects accidental corruption, not malicious rewriting. To create a managed receipt during installation, follow [checkout-assisted setup](#checkout-assisted-setup).

To check a shared Skill directory and scan host configuration for missing Skill paths in one read-only pass, give `--target` the `skills/` directory itself and `--host-root` its parent:

~~~bash
HOST_ROOT=/absolute/path/to/harness
python scripts/azhou_hub.py doctor --target "$HOST_ROOT/skills" --host-root "$HOST_ROOT" --json
~~~

Other vendors' Skills and old-name matches are informational. A name alone does not prove Hub ownership.

The four Foundation Skills are portable UX wrappers around a local checkout. They do not bundle the repository CLI or infer a harness home. Invoke them while working in an Azhou AI Hub checkout or provide that checkout path explicitly; the Skill then runs the checkout's `scripts/azhou_hub.py`.

## Check Codex discovery

If an installed Skill is missing in Codex, open a terminal with the same Codex configuration as the project you use. From an Azhou AI Hub checkout, pass the absolute path of that project:

~~~bash
python scripts/azhou_hub.py doctor --codex-project /absolute/path/to/project --skill super-ask-azhou
~~~

The check reports whether the installed Codex CLI finds the Skill in that project and whether each listed copy is enabled. It shows the entry path and scope. For a missing Skill, check the project folder and installation scope. For a disabled Skill, enable the intended copy in Codex. If an enabled copy is found, try `$super-ask-azhou` in a new chat in that project to confirm invocation. Add `--target /absolute/path/to/project/.agents/skills` to also check the installed bytes against the checkout.

## Checkout-assisted setup

The examples below use explicit links. On Windows without symlink privileges, use `--mode copy` in both preview and apply commands. The examples invoke the unversioned `python` interpreter and need Python 3.11 or later. If `python` is not on your PATH, as is common on macOS, [create the environment from the contributor setup](../CONTRIBUTING.md#start) once and run the examples inside it.

Run these commands from your local Hub checkout. Set `SKILL` to the package name on your skill card or the name Ask Azhou recommended. Set `SKILLS_HOME` to [the directory your agent host scans](#choose-your-agent-host). Preview the install first.

~~~bash
SKILL=super-repo-pedant
SKILLS_HOME=/absolute/path/to/harness/skills

python scripts/azhou_hub.py setup --skill "$SKILL" --target "$SKILLS_HOME" --mode link --json
~~~

Check the preview for the skill name and destination. Replace `<reviewed-planId>` with the preview's `planId`, then apply the install and run Doctor.

~~~bash
python scripts/azhou_hub.py setup --skill "$SKILL" --target "$SKILLS_HOME" --mode link --apply --plan-id '<reviewed-planId>' --json
python scripts/azhou_hub.py doctor --skill "$SKILL" --target "$SKILLS_HOME" --json
~~~

For an interactive install, omit `--json` from the preview. When there is work to do, Setup prints the complete apply command for your shell. Review the destination before running it.

Use `--mode copy` for a standalone snapshot. Setup is idempotent and fails closed on different or unowned destination content. It never replaces a package-manager installation or rewrites harness configuration.

To let this checkout later repair, switch or remove exactly what it installed, opt into a single-skill managed receipt:

~~~bash
python scripts/azhou_hub.py setup \
  --managed \
  --skill "$SKILL" --target "$SKILLS_HOME" --mode link --json

python scripts/azhou_hub.py setup \
  --managed \
  --skill "$SKILL" --target "$SKILLS_HOME" --mode link --apply --plan-id '<reviewed-planId>' --json
~~~

The first command previews the receipt path at `$SKILLS_HOME/.azhou/hub/receipts/$SKILL.json`. You can override the filename with `--receipt`. Keep the receipt: `repair`, same-target `migrate` between `link` and `copy`, and `uninstall` require it plus the same explicit `--target`. They fail closed if the source, target or installed content has drifted. The receipt integrity digest detects accidental corruption, not malicious rewriting. See the [foundation CLI contract](foundations.md).

Existing checkout-managed receipts under the prior metadata root are migration sources only. Diagnose and copy them without deleting the source:

~~~bash
python scripts/azhou_hub.py migrate-receipts --target "$SKILLS_HOME" --json
python scripts/azhou_hub.py migrate-receipts \
  --target "$SKILLS_HOME" --apply --plan-id '<reviewed-planId>' --json
~~~

The apply step revalidates each receipt's target, canonical source, digest and installed object identity before publishing `.azhou/hub/receipts/` atomically.

## Manual copy

For a fresh manual install, set these paths to your checkout and the skill root your host scans. Use Git Bash for this example on Windows.

~~~bash
REPO_ROOT=/absolute/path/to/azhou-ai-hub
SKILLS_HOME=/absolute/path/to/harness/skills
SOURCE="$REPO_ROOT/skills/super-repo-pedant"
DEST="$SKILLS_HOME/super-repo-pedant"

test -f "$SOURCE/SKILL.md" &&
  mkdir -p "$SKILLS_HOME" &&
  mkdir "$DEST" &&
  cp -R "$SOURCE/." "$DEST"
~~~

If the destination already exists, the command stops before copying. Follow the [update or uninstall instructions](#upgrade-or-uninstall) for the method that owns that copy. If copying fails after creating the destination, inspect that new directory before retrying.

Keep every runtime subdirectory: <code>references/</code>, <code>scripts/</code>, <code>assets/</code>, <code>templates/</code> and vendored runtime data. Do not copy repository-level <code>benchmarks/</code>.

## Development symlink

A symlink makes edits in your checkout visible immediately. Follow [checkout-assisted setup](#checkout-assisted-setup) with `--mode link` and your chosen skill name. Preview the plan before applying it. Setup reports a matching link as current and stops if the destination is occupied by a different file, directory, or link.

If a harness cached its skill catalog before the symlink existed, reload the harness or start a new task. Do not create duplicate copies to force refresh.

## Windows notes

All shell examples in this document are POSIX (`bash`/`zsh`) syntax. On Windows, run them in Git Bash (recommended; install Git for Windows) or translate:

| POSIX example | PowerShell equivalent |
|---|---|
| `SKILLS_HOME=/absolute/path` | `$env:SKILLS_HOME = "C:\absolute\path"` |
| `"$SKILLS_HOME"` | `$env:SKILLS_HOME` |
| `cp -R src dst` | `Copy-Item -Recurse src dst` |

- Checkout-assisted `setup` defaults to a standalone `copy` on Windows, with no symlink privilege required, and to a live `link` on macOS and Linux. Windows `--mode link` requires Developer Mode or a terminal with symlink privileges. If Windows returns WinError 1314, preview again with `--mode copy` and use its new plan ID. Setup never changes a reviewed plan from link to copy.
- Development symlinks follow the same privilege premise as `--mode link`; without Developer Mode prefer `--mode copy`.
- A linked install follows the checkout: when a canonical skill is retired upstream, remove the link and any registered lifecycle-adapter hooks before pulling the retirement commit — `python scripts/azhou_hub.py doctor --host-root <root>` reports stale hook paths. `--mode copy` and package-manager installs are frozen snapshots and keep working after a retirement.
- Some skill scripts print brand emoji to the console. On Chinese Windows the legacy code page (cp936) cannot encode them; if you see `UnicodeEncodeError`, prefix commands with `PYTHONUTF8=1` (PowerShell: `$env:PYTHONUTF8 = "1"`).
- Hook commands rendered by super-repo-pedant are POSIX shell syntax executed by the host shell: on Windows they require Git Bash; a PowerShell fallback is outside the supported claim.

If a Windows copy reports WinError 5, 32, or 33 at **publish staged skill**, do not run setup again blindly. If setup or migration reports `partial`, stop concurrent changes and inspect the reported staging directory, destination or receipt manually; do not automatically delete or retry. After confirming rollback completed and there are no unexpected skill directories, staging directories, or receipts, get a fresh dry-run plan before applying it. If the failure persists, check write access or ask your system administrator to investigate file locks; the error code does not identify the cause. The installer does not retry the rename or replace another copy.

Use the [Windows full-flow workflow](../.github/workflows/windows-full-flow.yml) to check receipt-owned `info → setup --managed → doctor` for both link and copy on a hosted runner. Link verification uses the runner's symlink privileges. The October 17 and September 13 receipts describe historical setup runs whose commands omitted `--managed`. See the [Windows verification scope](support-matrix.md#operating-system-support-deterministic-gate).

## One-path rule

For one canonical name, choose exactly one ownership mode and target root. Do not mix modes in one target root:

1. package-manager install;
2. checkout install (use `setup --managed` for one Skill per plan and keep its receipt);
3. manual copy;
4. development symlink.

Choose before installing: `install --component hub-skills` copies the catalog without managed receipts. You cannot use `setup --managed` to claim those copies later. For receipt-based repair, migration or uninstall, [preview and apply one plan per Skill](#checkout-assisted-setup) from the start.

Multiple copies cause stale selection, ambiguous provenance and updates landing in the wrong package.

## Skill-specific dependencies

- Repo Pedant uses Python standard library for its deterministic scripts. See [super-repo-pedant setup](../skills/super-repo-pedant/references/setup.md).
- Excalidraw Diagram needs Python 3.11+, uv, Playwright Chromium, npm packages and a Node.js version in its [locked runtime range](../skills/super-excalidraw-diagram/references/setup.md#runtime-requirements) for full render and export. Run the read-only browser preflight first and install Chromium only when the checker exits `2`.
- Azhou Info, Doctor, Setup and Verify require Python 3.11+ plus an explicit Azhou AI Hub checkout. Their package-local setup references state the narrower Git, Treehouse and write-access requirements.
- Arch Doc uses the Python 3 standard library for its `new_doc.py` scaffold and `verify_doc.py` closing gates. An optional local PlantUML CLI enables the per-diagram render gate and is skipped honestly when absent: [Arch Doc setup](../skills/super-arch-doc/references/setup.md).
- Archify runs a self-contained Node.js CLI and needs Node.js 18+ (`package.json` `engines.node`); do not run `npm install`. A local Chrome or Chromium is required for the native-diagram `finalize` browser gate and explicit explainer browser checks: [Archify setup](../skills/super-archify/references/setup.md).

No package requires <code>agents/openai.yaml</code> or a model-specific runtime copy.

## Offline recovery

Dependency installation is the only network-dependent step for the Excalidraw Diagram toolchain; rendering is offline afterwards. When the network is unavailable or a cache is incomplete — the recorded failure is a missing Playwright arm64 wheel during `uv sync --frozen` — recover from local caches instead of switching to an unlocked install.

### Warm the caches once on a matching host

Package caches are platform-specific. Fill them on an online host with the same OS and architecture as the offline target, using the same locked commands as a normal install:

~~~bash
uv cache dir
# default: ~/.cache/uv

npm config get cache
# default: ~/.npm

cd /absolute/path/to/super-excalidraw-diagram/references
uv sync --frozen

cd /absolute/path/to/super-excalidraw-diagram/scripts
npm ci --ignore-scripts
~~~

Copy both cache directories to the same locations on the offline host.

### Recover offline

~~~bash
cd /absolute/path/to/super-excalidraw-diagram/references
uv sync --frozen --offline
uv run python /absolute/path/to/super-excalidraw-diagram/scripts/check-playwright-runtime.py

cd /absolute/path/to/super-excalidraw-diagram/scripts
npm ci --offline --ignore-scripts
~~~

`uv sync --frozen --offline` installs exactly the locked versions from the local uv cache and fails instead of resolving anything new. `npm ci --offline --ignore-scripts` installs from `package-lock.json` out of the local npm cache with lifecycle scripts disabled — the same posture as the online install.

If the runtime check exits `2`, the Chromium build for the locked Playwright version is absent. A browser cannot come from the package caches alone: on the online host, print the exact artifact and install location, install once, and copy the browser cache directory over.

~~~bash
cd /absolute/path/to/super-excalidraw-diagram/references
uv run playwright install --dry-run chromium
# prints the install location, e.g. ~/Library/Caches/ms-playwright/chromium-1234 on macOS arm64

uv run playwright install chromium
~~~

Copy that directory to the same path on the offline host — or set `PLAYWRIGHT_BROWSERS_PATH` to the copied location on both hosts — and repeat the runtime check offline. Exit `0` means the browser is ready; exit `1` or `3` is a Playwright runtime or Python-package problem, not a missing browser, so fix that problem instead of copying browsers.

### Hard-won rules

- Copy, never move, a leased locked environment. A `uv sync --frozen` environment records absolute paths, and a treehouse worktree's path is recorded in its lease metadata. Moving either invalidates the recorded path; copy to the new location and keep the original until the copy verifies.
- Warm the caches with the same lockfile the offline host uses (`--frozen`, `npm ci`). A cache warmed from a looser resolve misses the exact versions the offline install needs.
- Stay on the declared seam: `uv sync --frozen`, `npm ci --ignore-scripts`, `uv run playwright install chromium`. Do not force an offline success with unlocked installs (`uv sync` without `--frozen`, `npm install`); that hides the drift the locks exist to prevent.
- Verify a recovered environment with the same checks as a fresh install — the runtime checker and the skill's own verify steps — before trusting anything it renders.

## Upgrade or uninstall

Use the method and scope that own the installed copy. From the same project, first confirm the skill's name, scope, and path. Check for local changes before updating or removing anything.

### Check a Skills CLI install

~~~bash
npx skills list --agent codex
npx skills check --project super-ask-azhou
~~~

The list example targets Codex. The project check reports upstream updates and local changes for the selected lock-tracked skill. For a user-wide install, add `--global` to `list` and replace `--project` with `--global` in `check`. In Skills CLI 1.9.1, the user-wide check can report that a skill is up to date even when its installed files have local edits.

A check downloads the package again to compare it with its source. A package above Skills CLI's size limits therefore needs the same two overrides in front of `check`:

~~~bash
SKILLS_DOWNLOAD_MAX_BYTES=40000000 SKILLS_EXTRACT_MAX_BYTES=40000000 npx skills check --project super-excalidraw-diagram
~~~

### Update or remove a Skills CLI install

Before updating, inspect the installed files and save any local edits you want to keep. For a user-wide install, first [compare the folder with the downloaded archive](#verify-what-you-installed), because the user-wide check does not report local edits. An update can replace the installed files. Run it only for the intended scope.

~~~bash
npx skills update --project super-ask-azhou
~~~

`update` downloads the package again. A package above Skills CLI's size limits therefore needs the same two overrides in front of `update` and of `npx skills update --project -y`, which updates every skill installed in the project. Keep `--project` in that command. Without it, `update -y` in a directory that has no project skills updates the user-wide skills without asking, and so does `update` without `-y` when it runs without a terminal, as inside an agent session:

~~~bash
SKILLS_DOWNLOAD_MAX_BYTES=40000000 SKILLS_EXTRACT_MAX_BYTES=40000000 npx skills update --project super-excalidraw-diagram
~~~

Before removing, list the skills across all hosts in this scope from a terminal. Confirm the skill name and path. If you may need the same revision again, record the source revision or save the installed files.

~~~bash
npx skills list
~~~

The list may group copies that share a name. Check the host's actual skill directory before removing a separate copy.

A copy under `.agents/skills/` can be shared by multiple hosts. Skills CLI 1.9.1 can report success for `--agent codex` while leaving that shared copy in place. Keep it if any host still needs it. Use the command below only after confirming that the Skills CLI owns the copies and every host in this scope can lose its copy of the named skill. Without an agent filter, this can remove separate host copies of that skill too.

~~~bash
npx skills remove super-ask-azhou
~~~

An agent session can run removal without an interactive confirmation. For a user-wide install, add `--global` to list and remove, and use it in place of `--project` for update. Run the list again and check the path as well as the command's output. See the [Skills CLI command reference](https://github.com/vercel-labs/skills/blob/main/docs/commands.md#skills-remove).

For a manual copy, review local changes before replacing the whole skill directory with the intended snapshot. For an unmanaged symlink, update its source checkout and rerun verification.

For a checkout-managed artifact, inspect before applying. Run the commands from a checkout that still matches the receipt: they revalidate the source, target and installed content, and fail closed when any of them has drifted.

Set `RECEIPT` to the exact path reported by Setup.

~~~bash
python scripts/azhou_hub.py repair --receipt "$RECEIPT" --target "$SKILLS_HOME" --json
python scripts/azhou_hub.py migrate --receipt "$RECEIPT" --target "$SKILLS_HOME" --mode copy --json
python scripts/azhou_hub.py uninstall --receipt "$RECEIPT" --target "$SKILLS_HOME" --json
~~~

A successful managed uninstall keeps its receipt unchanged and records the removal using a hard link under `.azhou/hub/uninstalled/`. Doctor verifies the record and that the target remains absent. The target filesystem must support hard links. A missing Skill can still appear as a warning when specifically selected for installation checks. If uninstall returns `partial`, stop concurrent changes and inspect the receipt and any reported record manually; do not automatically delete or retry. See the [recovery details](foundations.md#managed-checkout-lifecycle-explicit-opt-in).

If managed migration returns `partial`, stop concurrent changes and inspect the destination and reported retained backup before recovery. Do not automatically delete either or retry: another process may have created or changed them. Migration uses atomic no-replace publication for its backup, new artifact, and backup restoration; this does not exclude all concurrent changes during the surrounding checks.

Add `--apply` only after reviewing the JSON plan. There is no force overwrite, cross-root migration, hook cleanup or receipt-less adoption.

### Checkout upgrade: exclusive publication

Before upgrading, check the [release notes](../CHANGELOG.md) for retired Skills. Remove any checkout-managed installation of a retired Skill using the original checkout and receipt. Preview the uninstall, verify the Skill and target, then apply and archive the receipt before switching versions. If you already switched, restore the exact old source at the checkout path recorded in the receipt before previewing removal. A separate clone of the same tag does not satisfy the receipt. Leave unmanaged copies alone.

Hub <code>v3.0.0</code> changed checkout Setup, copy repair and managed migration relative to checkout `36234bb5f60ecb444121579d668178f581db0234`. Earlier code used a replace operation; <code>v3.0.0</code> requires an atomic no-replace rename. On a platform or filesystem without it, these operations can fail even if they previously succeeded.

Before upgrading, preserve the source revision, receipt and any local changes. From the upgraded checkout, run the relevant JSON preview above and review the target and receipt. Apply only after review, then run `python scripts/azhou_hub.py doctor --skill "$SKILL" --target "$SKILLS_HOME" --json` to check the result. If the operation reports the rename is unavailable, retain the existing installation and receipt; for a separate installation, choose a project on a filesystem that supports the operation and use the [project setup steps](#try-antigravity-desktop) with its own target and receipt. If a result is `partial`, follow the backup inspection guidance above before taking further action. A simulated unavailable API preserved an old managed link and receipt; a subsequent migration on the maintainer's macOS filesystem passed. Other platforms and filesystems remain unverified.

To move a managed installation to changed package bytes, use the checkout that still matches the old receipt to dry-run and apply `uninstall`. After confirming removal, archive that receipt outside the active receipts directory. Update the source checkout, run managed `setup` for the new revision, and verify the new install with `doctor`. For rollback, keep the old revision and use the same sequence in reverse with a fresh receipt. If the old source already drifted, inspect with `doctor` and recover the receipt's exact source at its recorded path before using this sequence.

Remove the legacy <code>neat-freak</code> name only after confirming <code>super-repo-pedant</code> resolves and passes its smoke checks. Do not keep a hidden alias unless a user explicitly needs a transition period.
