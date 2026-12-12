# Agent Compatibility pilot

This optional Hub integration checks a repository by running a deterministic scanner and three behavioral reviews. The startup reviewer tries the actual entry point, the validation reviewer runs a scoped check, and the docs reviewer corroborates the documented commands. The parent uses upstream's four-role workflow and scoring.

## Build a project package

Use Python 3.11 or later and Node.js 20 or later with npm. From the Hub checkout, build into a new destination with an existing parent.

```sh
python scripts/azhou_hub.py integrations agent-compatibility plan --host codex
python scripts/azhou_hub.py integrations agent-compatibility build --host codex --output /absolute/path/to/new-bundle
```

Choose `zcode`, `codex`, `claude-code` or `antigravity`. The output contains the host's project-scoped Skill and Agent directories. Copy the generated files into the project you open in that host and resolve any existing file conflicts before copying. In Codex, merge the generated `multi_agent_v2` setting into a pre-existing project config if one exists. The project must be trusted for Codex to use its config. Start a fresh session and invoke `check-agent-compatibility` on the selected repository.

For each host, `--layout native` emits a standalone plugin directory. Use the host's installation mechanism. Claude Code can load this directory for a single session with `--plugin-dir`. Antigravity's `agy plugin validate --strict <directory>` checks the package before installation. The Codex project layout separately places the Skill and four TOML roles where that project discovers them.

## Install a user-scoped native plugin

Generate a new, persistent directory for each host from a Hub checkout. The
marketplace remains the source for native refreshes; do not build it under a
temporary directory that will be deleted. Set `COMPAT_RELEASE` to a new
directory with an existing parent, and build the hosts you use:

```sh
mkdir -p "$HOME/.local/share/azhou-ai-hub/agent-compatibility/releases"
COMPAT_RELEASE="$HOME/.local/share/azhou-ai-hub/agent-compatibility/releases/my-build"
mkdir "$COMPAT_RELEASE"
for host in codex zcode claude-code; do
  python3 scripts/azhou_hub.py integrations agent-compatibility build \
    --host "$host" --layout marketplace --output "$COMPAT_RELEASE/$host"
done
python3 scripts/azhou_hub.py integrations agent-compatibility build \
  --host antigravity --layout native --output "$COMPAT_RELEASE/antigravity"
```

Use the matching host's native manager, after checking that its marketplace
name is not already registered from a different source:

```sh
# Codex / ChatGPT Desktop in Codex mode
codex plugin marketplace add "$COMPAT_RELEASE/codex"
codex plugin add agent-compatibility@azhou-agent-compatibility

# Claude Code
claude plugin marketplace add "$COMPAT_RELEASE/claude-code" --scope user
claude plugin install agent-compatibility@azhou-agent-compatibility --scope user

# ZCode (use the executable supplied by your installation)
zcode plugins marketplace add "$COMPAT_RELEASE/zcode"
zcode plugins install agent-compatibility@azhou-agent-compatibility

# Antigravity, an experimental host
agy plugin validate --strict "$COMPAT_RELEASE/antigravity"
agy plugin install "$COMPAT_RELEASE/antigravity"
```

Codex plugins supply the Skill but do not register the four custom agent types.
Install the generated `codex/agent-compatibility/agents/*.toml` files as
separate personal agents in `~/.codex/agents/` and enable
`codex features enable multi_agent_v2`. This copies the four files only when
none of the destination names exists:

```sh
mkdir -p "$HOME/.codex/agents"
python3 - "$COMPAT_RELEASE/codex/agent-compatibility/agents" "$HOME/.codex/agents" <<'PY'
from pathlib import Path
import sys

source, target = map(Path, sys.argv[1:])
roles = sorted(source.glob('*.toml'))
if len(roles) != 4 or any((target / p.name).exists() or (target / p.name).is_symlink() for p in roles):
    raise SystemExit('Expected four new role names; inspect existing files before installing')
created = []
try:
    for role in roles:
        destination = target / role.name
        with destination.open('xb') as output:
            output.write(role.read_bytes())
        created.append(destination)
except BaseException:
    for destination in created:
        destination.unlink()
    raise
PY
codex features enable multi_agent_v2
```

Native plugin removal does
not remove these separate role files. To remove them, first compare each with
its recorded build source and remove only the matching files you installed;
retain any file changed by its owner. The feature flag is shared with other
workflows and is not automatically disabled.

Start a fresh host session and invoke `agent-compatibility:check-agent-compatibility`
(Antigravity also exposes `check-agent-compatibility`). The Skill passes the
selected repository and locked scanner path to four named roles. Report an
unavailable role or failed command as such. A plugin list or manifest validation
establishes registration or discovery, not successful execution.

Uninstall via each host's native plugin manager. Remove the dedicated
marketplace only after it no longer supplies installed plugins. Keep the
generated source directory while it is registered as a marketplace; for a
later update, build a new directory and follow the host manager's source and
upgrade rules rather than overwriting a live source. See the
[support matrix](../../docs/support-matrix.md#optional-integrations) for
dated host observations and the Codex role boundary.

The bundled scanner installs its locked npm dependencies in a temporary directory with lifecycle scripts disabled. The npm registry or a populated npm cache must be reachable. The behavioral reviewers may run repository commands. For an unfamiliar repository, use an isolated checkout and the host's sandbox and permission prompts.

## Provenance

The [original plugin tree](https://github.com/cursor/plugins/tree/8b41f6814e682e6c9614ab8537724a0dc72bdc3a/agent-compatibility) is in `upstream/` with its MIT license. The builder checks its Git tree identity. The Hub adapter preserves the four-role workflow and scoring, renders host Agent metadata and replaces the floating scanner invocation with [agent-compatibility 0.1.7](https://www.npmjs.com/package/agent-compatibility/v/0.1.7) under an npm lockfile. The scanner package declares ISC. Host settings and installations remain under the host's control.
