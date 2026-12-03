---
name: azhou-workbench
description: Open and read the Azhou Agent Workbench session performance panel for the current Codex conversation.
---

# Azhou Agent Workbench

1. Call the `azhou-agent-inspector` MCP tool `session_performance` once with `{}` (no arguments).
2. Summarize the returned session metrics concisely, or honestly report `unavailable`, `unbound`, or `read-error` without inventing numbers.
3. If Codex renders an expandable Workbench card in the reply, let the user know they can open the side panel from that card.
