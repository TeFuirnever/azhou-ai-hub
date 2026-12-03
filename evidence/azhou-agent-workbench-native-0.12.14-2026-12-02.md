# Workbench 0.12.14 user-profile verification

On 2026-12-02, the three native plugin managers updated the maintainer's existing macOS user profiles from Workbench 0.12.13 to 0.12.14. The installed files matched source revision `43569760c474c7f795c6a5a5fe290cae9ba7326e`. Codex and ZCode use a local snapshot of that revision for the Workbench marketplace. The private installation receipt retains the previous payloads, source and installed paths, and file hashes.

## Antigravity Desktop 2.36.0

The installed plugin appeared as 0.12.14. The timing Hook was enabled. Restarting the Workbench MCP server from Customizations loaded the updated panel. A new conversation invoked `session_performance` with one-time permission and opened the sidebar while the turn was running. Refresh after completion showed the latest completed turn, total duration, whole-turn throughput, input and cached Token counts, and model invocation speed. A blank conversation did not display the previous snapshot. Returning to the completed conversation restored its panel.

Later the same day, the native manager updated Antigravity to revision `b56db44b392f75409d5d4145961d8e0d0e800d1e` in the existing profile. All 14 input and runtime files matched the source archive. The manager showed the two Hook groups and transcript-based Token observation off by default. After restarting the Workbench MCP service from the native manager, opening the side-pane Plugins menu showed how to request Workbench from the current conversation and kept Refresh disabled. In a clean project, a model-initiated `session_performance` call opened and bound the panel, which showed the turn running. After completion, a manual refresh showed 42.2 seconds. Output throughput was unavailable with transcript-based Token observation off. Switching back to the original conversation did not carry the reading.

## ZCode Desktop 4.1.2

After restarting ZCode, the composer status opened the shared session panel. The blank session showed no readings. A real turn advanced the panel from running to completed and showed whole-turn throughput, generation speed, and observed Context usage. The Refresh control updated the panel and the dashboard button opened the existing history view. Opening the panel in another blank session showed no readings from the completed turn.

## Codex

The native manager reported Workbench 0.12.14 enabled. A fresh App Server using the existing user profile launched the installed 0.12.14 MCP runtime and invoked `session_performance` in an ephemeral conversation. The already open Desktop session sidebar was not verified.
