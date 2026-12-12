# Setup and verification

Super Agent Cast is instruction-only and has no runtime dependency. Install only this canonical package using the Hub's normal Skill setup. It installs no provider, bridge, hook, MCP server, or agent configuration.

Verification equals loading the installed SKILL.md package from its canonical directory. Dispatch is a separate check: a host must expose the named agent through an authorized, scope-limited route. Without that route, verify that the Skill returns a handoff and does not claim that it called the second agent. No general host or provider support is claimed.
