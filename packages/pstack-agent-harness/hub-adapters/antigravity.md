# pstack in Antigravity Desktop

This is an experimental host adapter. Read it before using a bundled pstack
skill. Antigravity's tool schemas and permissions, the user's instructions,
and the project rules take precedence over Cursor-specific instructions.

| pstack instruction | Antigravity handling |
| --- | --- |
| `Task` or a named subagent | Use `invoke_subagent` only when the host and task permit delegation. Give each subagent the absolute skill or agent instructions it needs. If a required independent reviewer is unavailable, report the hold. |
| `AskQuestion` | Use `ask_question` when available, otherwise ask in chat. |
| Read, search, edit, shell, or web | Use the corresponding host tool and its actual schema; never assume Cursor field names. |
| Model slug or reasoning budget | Antigravity subagents use host-supported model tiers. Do not invent a mapping from Cursor slugs; use the host's available selection and disclose when a requested model or independent vendor cannot be selected. |
| Cursor model sheet or `/setup-pstack` | Do not write `~/.cursor/rules/pstack-models.mdc`. This adapter does not provide an Antigravity model-sheet lifecycle. |
| Background worker, browser, or workflow hook | Use the native capability only when available and authorized. Do not claim equivalent behavior from a similarly named tool. |

Skills that require an unavailable host capability must report that limit rather
than silently substituting a different workflow. No session hook is installed by
this adapter. Plugin discovery does not prove that all bundled workflows run.

Host contracts: [plugins](https://antigravity.google/docs/build-plugins/),
[subagents](https://antigravity.google/docs/subagents), and
[hooks](https://antigravity.google/docs/hooks).
