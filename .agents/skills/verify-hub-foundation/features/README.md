# Foundation CLI verification map

Run from the checkout root with Python 3.11+ and Git. Every recipe begins with the [Skill's launch and doctor checks](../SKILL.md). The helper captures actual CLI calls and uses an isolated target for setup. Start a fresh run for each attempt so earlier evidence stays available.

| Journey | Public commands | Observable result |
| --- | --- | --- |
| [Identify a checkout](identity.md) | `version`, `info` | Git and the CLI agree on the revision, and the CLI lists the expected Foundation commands. |
| [Diagnose a checkout](doctor.md) | `doctor` | Named checks show whether the checkout is ready. |
| [Preview Skill setup](setup-preview.md) | `setup`, then `doctor --target` | A concrete plan is returned, the target stays empty, and doctor confirms the Skill is absent. |
| [Run repository verification](verify.md) | `verify` | The repository gate reports its aggregate result and returns its exit code through the CLI. |

Use the same public entry point and arguments as the affected journey. Each result covers the recorded argv and checkout. The [Foundation command contract](../../../../docs/foundations.md) lists additional options such as managed lifecycle, Treehouse diagnostics, and Codex discovery.
