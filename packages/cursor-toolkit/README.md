# Cursor Engineering Toolkit

This optional integration packages Thermos, CLI for Agents, and four Cursor Team Kit workflows. Thermos delegates correctness and maintainability review to two reviewers. CLI for Agents guides command design and review. Team Kit provides CLI and UI drivers, evidence comparison, and a standalone HTML PR review.

The upstream directories and their MIT licenses remain intact under `upstream/`. The Hub builder adds a host dispatch instruction to the generated Thermos Skill and translates its two agent definitions. It also adapts the generated PR review canvas to combine paginated GitHub results, use exact filenames as patch keys, and preserve diff content and line numbers when imports are hidden or newline markers are present. The source commit and tree identities are recorded in `hub-package.json`.

## Build

From the Hub checkout, use Python 3.11 or later and an absolute, new output directory with an existing parent:

```sh
python scripts/azhou_hub.py integrations cursor-toolkit plan --host codex
python scripts/azhou_hub.py integrations cursor-toolkit build --host codex --output /absolute/path/to/new-bundle
```

Choose `zcode`, `codex`, `claude-code` or `antigravity`. The Codex target is intended for Codex CLI and ChatGPT Desktop's Codex mode. The project layout contains Skills and the two reviewer roles. Copy the files into the target project after inspecting existing names and configuration. For Codex, merge the generated `multi_agent_v2` setting into the project configuration and trust the project. Start a new session and invoke a Skill by name.

ZCode, Claude Code and Antigravity also support `--layout native`. Install that output with the host's plugin manager or load it for an isolated session. Antigravity offers `agy plugin validate --strict <directory>` before installation. The PR review needs GitHub CLI, `jq`, a shell with `pipefail`, and access to the selected PR. UI and terminal verification need the appropriate local browser or terminal tools.

The Thermos Skill and reviewer names also appear in the Hub pstack distribution. In a Claude Code native plugin session, the generated dispatcher requests the `cursor-toolkit:`-qualified reviewer types so the two plugins can be distinguished. For other layouts, check discovery in the target host and avoid activating duplicate names in the same scope. Host installation, Skill discovery and an actual task each require separate verification. Review findings against their cited source and test evidence.

The generated Thermos dispatcher asks reviewers to use this bundle’s rubrics and requests a separate verification pass. Numerical observations use the bundled Python 3 renderer. It formats the supplied cases without deriving ratios or verifying the inputs. When the renderer cannot run, the workflow calls for an unverified finding without numerical claims. If the verification pass is unavailable, the workflow asks the host to disclose that limitation.

## ZCode read-only reviews

ZCode Desktop's Workspace Memory is a host setting, not a Thermos tool. A session with it enabled can extract and write project memories after the review, even when the prompt asks for no writes. For a review that must not write memories, turn off **Settings → Memory → Workspace Memory** before starting a new session. This user-level setting affects all new ZCode sessions while off. Restore your original setting after the review; do not assume an existing session has adopted the new setting. Check the host's permissions separately for file and command access. The Skill cannot enforce a filesystem-wide read-only boundary.

## Checking a numerical finding

The generated Skill asks an independent verifier to reproduce both reviewers’ observations. Claude Code runs the reviewers in the foreground to avoid late notifications. For one numerical regression the final answer contains only the changed location, supporting source and table. Ask separately for an explanation if needed.

ZCode can translate labels after checking a draft. Ask it to keep the renderer function notation verbatim. Its generated renderer labels the change with `Δ` and shows the inputs (`args`), original output (`baseline(*args)`) and current output (`changed(*args)`). These labels describe the comparison and require no functions with those names in the project. Use the checker from the same host bundle.

For a single numerical regression, compare the full response with independently reproduced cases. From the generated `thermos` directory, run `python3 -I -B render_cases.py --check` with a JSON object on stdin. Set `report` to the entire response and `evidence` to an object such as `{"location":"module.py:8","source":"test_module.py:9","cases":[[[2,3],5,6]]}`. Each case contains the numeric arguments, baseline and changed result. Exit zero means the table matches, ignoring surrounding whitespace. Extra commentary or different values fail the comparison.

This optional check does not intercept a host's messages or run the code being reviewed. A host may still add incorrect claims outside a correct table. The Hub host observations describe that limitation.
