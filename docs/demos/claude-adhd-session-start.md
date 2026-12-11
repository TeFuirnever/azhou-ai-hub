# Optional project startup for Super i-have-adhd

The Skill is on demand by default. This example is for **Claude Code on a POSIX shell**. It is not loaded by Hub setup and does not change the Skill archive.

1. Install the Hub Skill for this project using the [project-level install instructions](../installation.md).
2. In the project that should opt in, add the single `SessionStart` entry from [the example JSON](claude-adhd-session-start.json) to your **local** `.claude/settings.local.json`. If the file already has settings or hooks, merge the entry; do not replace the file or its other entries. Keep it out of version control.
3. Start a fresh session. The `startup` event sends a short message asking Claude to use the already installed Skill. The hook does not install anything, read project files, grant permissions, or run a network request. The host still has to discover the Skill for the mode to start.
4. To stop in the current conversation, say “stop adhd mode” or “关闭分步模式”. To stop opting in for new sessions, remove only the entry you added. The next fresh session returns to ordinary on-demand use. The hook does not run on resume or compaction.

The [upstream v0.5.0 setup](https://github.com/ayghri/i-have-adhd/blob/v0.5.0/INSTALL.md#always-on-optional) uses a flag in the host configuration and puts the rules in session context. This Hub example instead uses a project-local opt-in and leaves the full rules in the Skill. See the [Claude Code hook schema](https://code.claude.com/docs/en/hooks#sessionstart). Other harnesses, Windows shells, and model obedience are not implied by the hook firing.
