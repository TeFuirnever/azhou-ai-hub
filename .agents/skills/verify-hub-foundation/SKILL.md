---
name: verify-hub-foundation
description: Drive the Azhou AI Hub Foundation CLI from a checkout and capture user-path evidence for info, version, doctor, setup previews, and repository verification. Use when reviewing or changing these CLI contracts or Skill packaging.
metadata:
  internal: true
---

# Verify the Azhou AI Hub Foundation CLI

Read the [feature map](features/README.md) and select the journeys affected by the change. The primary surface here is the checkout CLI. [Agent Skill adapters](../../../docs/foundations.md#agent-skill-ux-layer), [website browser checks](../../../CONTRIBUTING.md#component-tests) and [native integrations](../../../docs/integrations.md) have their own entry points and evidence.

## Launch

From the checkout root, use Python 3.11+ and Git:

```sh
python3 scripts/azhou_hub.py version --json
git rev-parse HEAD
```

The CLI is ready when it exits 0 with schema `azhou-ai-hub.version.v1` and a commit matching Git. Each invocation is a short-lived process. This CLI needs no server, port, credentials or database seed. For the `verify` journey, prepare the [contributor environment](../../../CONTRIBUTING.md#start) first and use its interpreter for the runner and CLI.

## Doctor

```sh
python3 scripts/azhou_hub.py doctor --json
```

This read-only check should exit 0 with schema `azhou-ai-hub.doctor.v1`, `valid: true`, `status: healthy`, and passing `repository_shape`, `python`, and `git_metadata` rows. The Git row identifies the checkout HEAD. Inspect named checks if any assertion fails. Basic doctor skips optional target, host and full-gate checks when no corresponding flags are supplied.

## Drive

Run the public `scripts/azhou_hub.py` command through the selected [feature recipe](features/README.md). Use an isolated checkout for version-bound evidence. The runner uses a fresh, empty directory for every setup target and performs previews without `--apply`. The runner takes no real harness target as input.

## Evidence

The runner prints the absolute path to a unique `azhou-hub-foundation-proof-*` directory outside the checkout. Each CLI or Git step records its argv and working directory (`.command.json`), stdout (`.out`), stderr (`.err`) and exit code (`.exit`). `result.json` records the journey verdict and whether cleanup completed. The setup preview also records directory listings before and after the action and reads the installation state from a second public command, `doctor --target`. The checkout version is checked again after the preview.

For `verify`, keep the checkout frozen for the full run. The runner retains the before-and-after Foundation scope reports and runtime fingerprints. If checkout or verifier inputs differ, the journey fails and the gate transcript remains available.

Report the action and matching observed state together. If a journey lacks a precondition, retain the attempted command and failure. A preview proves the planned action and observed local state. If the claim includes network behavior, capture separate network evidence. Installed bytes, Codex catalog discovery, and actual host invocation each require their own journey.

## Cleanup

The runner removes its own `scratch-*` directory on ordinary success or failure. No process is kept running between commands. Afterward, check that `result.json` reports `scratch_removed: true`, that the scratch path is absent and that the command transcripts still exist. After a hard interruption, inspect the reported directory and remove only the runner's `scratch-*` child after checking that the runner has exited. Retain the evidence directory.

## Helpers

```sh
.agents/skills/verify-hub-foundation/scripts/run-proof.py identity
.agents/skills/verify-hub-foundation/scripts/run-proof.py doctor
.agents/skills/verify-hub-foundation/scripts/run-proof.py setup-preview
.venv/bin/python .agents/skills/verify-hub-foundation/scripts/run-proof.py verify
```

The executable uses `python3` on `PATH` by default. To keep a run under an existing directory outside the checkout, pass `--evidence-root /path/to/directory`. For launch and doctor alone, use the commands above or their captured versions from any helper run. Preserve the receipt and transcripts from each run, including failures.
