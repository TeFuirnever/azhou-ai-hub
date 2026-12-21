# Candidate discovery: 2026-12-20

- Worktree baseline: `1a63086e`. SHA-256 aggregate over sorted relative file names, NUL separators, and bytes: `c17d780e882a0fc4f81a4c897c81e3730dc0266ac9ef91d830a16737441d89c0`.
- Claude Code 2.1.353 on macOS: a headless stream-JSON initialization returned one `super-makers-mark` command from the temporary project's `.claude/skills`.
- Pi 1.10.0 on macOS: RPC `get_commands` returned one `skill:super-makers-mark` with one-run project trust. The same project returned none when trust was denied.
- Both copies matched the candidate digest. Temporary profiles were removed. No model prompt, daily installation change, external credential, or publish action was involved.
- Scope: discovery only. No model invocation, live PR rendering, ChatGPT Desktop, ZCode, or Antigravity support is claimed.

## Explicit invocation with a loopback fixture

Both installed binaries completed one explicitly requested invocation on an isolated project using a synthetic cross-host attribution case. Claude Code sent one Messages request and Pi sent one Chat Completions request to a local mock. Each captured body contained the artifact-origin guard from the candidate Skill and the synthetic case. Both hosts returned the scripted mock result. No remote model was called.

This verifies native command expansion and transport, not whether a real model follows the attribution rules. The CLI still has no evidence about ChatGPT Desktop, ZCode, or Antigravity invocation.

## Cross-host catalog and attribution checks

| Host entry tested | Exact outcome |
|---|---|
| Bundled Codex App Server 0.179.0-alpha.5.1 | Native `skills/list` in a disposable Git project reported exactly one enabled candidate at its expected project path. This was not a Desktop UI check. |
| ZCode CLI bundled with Desktop 4.2.1 | Native JSON catalog reported one exact project-scoped candidate, source `agents`. This was not a Desktop UI check. |
| Antigravity CLI 1.6.1 through ACP | Protocol v1 initialization succeeded in a temporary profile. `session/new` returned `-32000 Authentication required` before returning a project catalog. No credential was supplied and no model prompt was sent. |

Two independent cloud model sessions each answered six synthetic attribution scenarios against the same expected labels. Each scored 6/6. The scenarios included a Pi artifact previewed in Claude, unknown origin with an embedded false credit, a Codex CLI artifact opened in Desktop, Hub-only contribution, existing author credit, and a task with no badge request. The sessions assessed footer choice, not file edits or authenticated host behavior.
