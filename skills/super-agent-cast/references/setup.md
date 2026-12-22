# Setup and verification

Super Agent Cast is instruction-only and has no runtime dependency. Install only this canonical package using the Hub's normal Skill setup. It installs no provider, bridge, hook, MCP server, or agent configuration.

The optional native Pi reviewer is a separate [Hub project package](https://github.com/TeFuirnever/azhou-ai-hub/tree/main/packages/super-agent-cast). It does not ship with this Skill or activate through a model call. If already installed and configured, offer the user the explicit /azhou-cast command for an approved text-only brief; without confirmed use, label the result as a handoff. Never imply bounded implementation uses that route.

Verification equals loading the installed SKILL.md package from its canonical directory. Dispatch is a separate check: a host must expose the named agent through an authorized, scope-limited route. Without that route, verify that the Skill returns a handoff and does not claim that it called the second agent. No general host or provider support is claimed.
