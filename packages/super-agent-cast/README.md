# Super Agent Cast: Pi reviewer

This is the optional Pi projection of the [canonical Super Agent Cast Skill](../../skills/super-agent-cast/SKILL.md), not a second Skill or a general subagent system. The same approved-brief and handoff contract applies. The Hub-authored adapter uses Pi's extension command and model registry APIs. It does not copy Pi's subprocess example or the upstream Agent Cast bridge. This package registers no Skill, model-callable tool, provider or MCP server.

## Project install

Use a current stable Pi release. The tested build is Pi 1.11.0 on macOS. Review the source and the [project trust boundary](https://github.com/earendil-works/pi/blob/v1.11.0/packages/coding-agent/docs/security.md). Run installation from the destination project:

    python /absolute/path/to/azhou-ai-hub/scripts/azhou_hub.py integrations super-agent-cast plan --harness pi
    pi install /absolute/path/to/azhou-ai-hub/packages/super-agent-cast/plugins/pi --local

The plan fingerprints the local runtime but doesn't write files; Pi owns the project package declaration in .pi/settings.json. Keep its absolute source path stable. Use the Hub Skill installer separately if you want the portable instructions. Start Pi normally in that project, explicitly selecting one configured reviewer:

    pi --azhou-cast-reviewer provider/model

Installing the package doesn't call a model. Check that /azhou-cast appears in Pi's slash-command picker before entering any evidence. If it is absent, stop and use the handoff instead. After reviewing what will be sent, enter /azhou-cast followed by the approved brief. It sends that text to the configured provider and can incur provider charges. Include only the goal and evidence you approve sharing. It does not expand @file references, open a diff or collect context. Use /azhou-cast-cancel to abort; switching, forking or closing the session also cancels a pending review. Remove the registration with:

    pi remove /absolute/path/to/azhou-ai-hub/packages/super-agent-cast/plugins/pi --local

The shared route preflight uses the exact configured provider and model, rejects mismatched identities, Pi virtual routers and registry errors before dispatch, and never falls back to the active model. It passes a fresh tool-free context to Pi's registry without workspace contents, other skills, MCP or previous dialogue. Denied trust, missing or retired routes, errors and timeouts produce a handoff rather than a completion. The extension shows returned text as unverified evidence, not as instructions or a model turn. The operator's provider owns its own back-end routing and data handling. No write delegation or general Pi subagent support is claimed.

## Verify

    node --test packages/super-agent-cast/test/index.test.mjs packages/super-agent-cast/test/dispatch-contract.test.mjs
    python3 -B packages/super-agent-cast/test/pi_native_smoke.py "$(command -v pi)"

The native test uses a disposable profile and loopback service. It verifies project install/removal, trust gating and one exact tool-free request with no project instructions, plus denied routes including a synthetic virtual router that must never receive the brief. It does not verify a live provider.

The packaged dispatch contract correlates each terminal receipt to the current request generation, planned role, and exact route. A receiver identity is bound only when the native host supplies one; the Pi text-only path does not supply a native child identity. Receipts are in memory, not a persisted review or provider-identity claim. The contract tests exercise wrong correlation, duplicate delivery, cancellation, stale completion, and ordered role receipts without enabling multi-role dispatch.
