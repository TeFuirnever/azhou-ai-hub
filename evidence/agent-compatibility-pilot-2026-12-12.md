# Agent Compatibility pilot acceptance — 2026-12-12

## Inputs

- Plugin source: [Cursor Agent Compatibility at `8b41f6814e682e6c9614ab8537724a0dc72bdc3a`](https://github.com/cursor/plugins/tree/8b41f6814e682e6c9614ab8537724a0dc72bdc3a/agent-compatibility), Git tree `15e6ab7fb112967ab0933cb80147cb674e2a4444`.
- Scanner: `agent-compatibility@0.1.7` and the package npm lock. Its tarball uses `sha512-ZAViWvlUuhyV38KM+iExdld2w7x0QjkJkmCzLXZDsq4USRiq+BkjgsNfaM+v4htSDtAsHM90jsfYKmRGR/ivog==`.
- Evaluation subject: [Azhou AI Hub at `3a9b5434b9645cdbc652c65b19eff03ebb234a19`](https://github.com/TeFuirnever/azhou-ai-hub/tree/3a9b5434b9645cdbc652c65b19eff03ebb234a19), detached in a separate disposable checkout for each host. The generated project configuration was excluded from Git status.

## Checks

Each host received the same four-role task. The startup check exercised the Hub's real CLI entry, reporting the tested revision. The validation check ran the 16 tests in the existing integration-common suite. The docs check read the published integration command and checked its live JSON output.

| Role | Actual command or operation | Observable result |
|---|---|---|
| `compatibility-scan-review` | `python3 <generated-skill>/scanner/scan.py <checkout>` | Scanner JSON, deterministic score and findings |
| `startup-review` | `python3 scripts/azhou_hub.py info --json` | `azhou-ai-hub.info.v1` and the pinned revision |
| `validation-review` | `python3 -m unittest discover -s tests -p test_integration_common.py` | 16 tests and `OK` |
| `docs-reliability-review` | Read `docs/integrations.md` and run `python3 scripts/azhou_hub.py integrations list --json` | `azhou-hub.integrations.v1` and the two entries in the tested revision |

## Host observations

| Host | Observed execution |
|---|---|
| ChatGPT Desktop 26.1204.51411, Codex | In a new Desktop project conversation, the project Skill dispatched all four named native agent types. Each child ran its corresponding check against the pinned checkout and the four commands exited 0. The scanner returned 69 and the integration-common suite passed 16 tests. The host project and the reviewed checkout were separate paths. |
| Antigravity Desktop 2.39.0 | The project Skill invoked all four named subagents and reported all four commands exited 0. The reported aggregate was 75. In the first attempt the four executors rejected the unavailable `list_directory` tool. The successful rerun used the corrected `read_file` and `run_command` allowlist. |
| ZCode Desktop 4.2.0 | The project dispatched all four named native roles. The task's final report recorded exit 0 for each command, a raw scanner score of 69, 16 passed tests and a composite score of 76. Two earlier model routes returned quota errors before execution. The completed run used an existing configured route. |
| Claude Code 2.1.345 | The project Skill dispatched all four named native roles. Each child executed its check successfully in the configured MiMo test run. Raw scanner score 69. A direct-login attempt and an earlier GLM attempt were blocked by authentication and HTTP 429 respectively. |

The raw scanner and behavioral scores measure the tested repository on this harness setup. This run did not change the source checkout or pstack. Raw transcripts, app session IDs and private host paths stay outside the repository.
