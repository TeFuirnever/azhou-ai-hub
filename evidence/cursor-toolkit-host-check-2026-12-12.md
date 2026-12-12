# Cursor Engineering Toolkit host check — 2026-12-12

The candidate bundles eight selected Skills and two Thermos reviewer definitions from Cursor commit `8b41f6814e682e6c9614ab8537724a0dc72bdc3a`. The source tree identities and the generated host layouts were checked in an isolated Treehouse worktree. The native validation and CLI cases used temporary outputs. No persistent host installation was performed.

| Check | Observation |
| --- | --- |
| Project builds | ZCode, Codex, Claude Code and Antigravity builds passed the integration tests. The tests also check source drift, a changed-input failure and output collision. |
| Native validation | ZCode CLI 0.18.4 validated the plugin without diagnostics. Claude Code 2.1.345 validated its plugin with metadata warnings. Antigravity CLI 1.5.29 strict validation found eight Skills and two Agents without errors or warnings. |
| Skill discovery | ZCode CLI listed all eight project Skills from the temporary project. |
| CLI design review | All four CLIs loaded the generated `cli-for-agents` Skill and answered the same prompt about a menu-only `ship` command. Claude Code used its native plugin; the other three used project Skills. ZCode needed a temporary copy of its bundled CLI and provider configuration in the relative layout expected by that CLI. |
| Desktop Skill discovery | ZCode Desktop loaded `cli-for-agents` from a temporary project and answered the synthetic CLI review after switching from a quota-exhausted model to an existing configured model. Antigravity Desktop showed that it explored the generated project Skill and began its review. ChatGPT Desktop GUI control was denied by the environment; its desktop interaction was not verified. |
| Thermos, ZCode Desktop | The desktop reported dispatching both named reviewers, and its UI showed two active tasks. Their completed results were not observed. |
| Thermos, Codex | Two separately dispatched subagents read the generated reviewer definitions and Skills, reviewed the same synthetic cache-key diff, and returned findings. This was an explicit dispatch by the caller, not a test of automatic project role discovery. |
| Thermos, Claude Code | An initial native plugin invocation selected the installed pstack's same-named roles, not this plugin's roles. After the generated dispatcher was updated to use the plugin-qualified names, a separate invocation on an isolated Git diff started and completed both `cursor-toolkit:` reviewers. The result identified `invoice.py:3` and the failing test's actual and expected values. |
| Thermos, Antigravity | A sandboxed CLI response reported both named reviewers and their findings on the synthetic diff. A second structured run recorded two named `invoke_subagent` calls and a successful response. |
| Thermos, ZCode | The first CLI attempt returned an empty response. On retry, structured host events recorded both named reviewers starting and completing. The final response added code and operational details absent from the supplied diff, so review accuracy remains unverified. |
| Team Kit terminal driver | A Codex CLI session loaded `control-cli`, exercised a synthetic Python CLI in a terminal, and observed exit 0 and its expected output. |
| Team Kit HTML | The upstream Team Kit PR review template and renderer displayed the deletion and addition in a synthetic diff in headless Chrome. |

An additional Antigravity Desktop session dispatched and completed both named reviewers on an isolated Git diff; the final report identified the changed calculation and the failing test. A Codex CLI attempt without a trusted project reported that the project reviewers were unavailable; project trust was not enabled by that run. These observations do not establish a successful ChatGPT Desktop project session.

The checks use synthetic examples. They do not establish a real PR workflow, complete Thermos dispatch on every host, or the end-to-end UI and terminal verification Skills.
