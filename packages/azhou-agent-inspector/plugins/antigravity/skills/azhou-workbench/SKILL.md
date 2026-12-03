---
name: azhou-workbench
description: Open and bind the Azhou Agent Workbench side panel to the current Antigravity conversation so timing and optional Token metrics can be inspected and refreshed.
---

# Azhou Agent Workbench

1. Call the `azhou-agent-workbench_workbench` MCP tool `session_performance` once with `{}` (no arguments).
2. If the host prompts for MCP tool confirmation, wait for the user's decision without retrying or bypassing it.
3. Reply with one short confirmation line once the panel updates, or honestly report a tool failure or `unbound` state if the call fails or returns `unbound`.
