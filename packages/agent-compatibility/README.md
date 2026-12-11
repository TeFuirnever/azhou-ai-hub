# Agent Compatibility pilot

This optional Hub integration checks a repository by running a deterministic scanner and three behavioral reviews. The startup reviewer tries the actual entry point, the validation reviewer runs a scoped check, and the docs reviewer corroborates the documented commands. The parent uses upstream's four-role workflow and scoring.

## Build a project package

Use Python 3.11 or later and Node.js 20 or later with npm. From the Hub checkout, build into a new destination with an existing parent.

```sh
python scripts/azhou_hub.py integrations agent-compatibility plan --host codex
python scripts/azhou_hub.py integrations agent-compatibility build --host codex --output /absolute/path/to/new-bundle
```

Choose `zcode`, `codex`, `claude-code` or `antigravity`. The output contains the host's project-scoped Skill and Agent directories. Copy the generated files into the project you open in that host and resolve any existing file conflicts before copying. In Codex, merge the generated `multi_agent_v2` setting into a pre-existing project config if one exists. The project must be trusted for Codex to use its config. Start a fresh session and invoke `check-agent-compatibility` on the selected repository.

For ZCode, Claude Code and Antigravity, `--layout native` emits a standalone plugin directory. Use the host's installation mechanism. Claude Code can load this directory for a single session with `--plugin-dir`. Antigravity's `agy plugin validate --strict <directory>` checks the package before installation. Codex uses the project layout to discover both the Skill and four TOML roles.

The bundled scanner installs its locked npm dependencies in a temporary directory with lifecycle scripts disabled. The npm registry or a populated npm cache must be reachable. The behavioral reviewers may run repository commands. For an unfamiliar repository, use an isolated checkout and the host's sandbox and permission prompts.

## Provenance

The [original plugin tree](https://github.com/cursor/plugins/tree/8b41f6814e682e6c9614ab8537724a0dc72bdc3a/agent-compatibility) is in `upstream/` with its MIT license. The builder checks its Git tree identity. The Hub adapter preserves the four-role workflow and scoring, renders host Agent metadata and replaces the floating scanner invocation with [agent-compatibility 0.1.7](https://www.npmjs.com/package/agent-compatibility/v/0.1.7) under an npm lockfile. The scanner package declares ISC. Host settings and installations remain under the host's control.
