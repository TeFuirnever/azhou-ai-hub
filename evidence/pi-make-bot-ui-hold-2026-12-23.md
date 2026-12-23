# Pi make-bot-ui: adapter still required (2026-12-23)

Scope: Hub main `62df79425a8f1eef237ae831d96807b5b7c2da8e`, tree `13e4fcf0a14a601b1c611c3154594c1da63fd746`; Pi 1.11.0 on macOS. The independently checked-out candidate with the same tree is byte-identical to this main revision before this evidence change.

The pinned `packages/pstack-agent-harness/pstack/skills/make-bot-ui/SKILL.md` (SHA-256 `ad19d0bc6764287ec08c2521701974e7dac941f72e4d0fe81a24f4614494586f`) explicitly requests a Grok Bot routine creation tool, a host-provided secret-request card, a Cursor webhook endpoint, authenticated server POSTs, and external Tailscale exposure. Those are not ordinary Pi Skill discovery or invocation operations.

Pi's installed SDK documents extensions for external integrations, including webhooks, and exposes `registerCommand`, `registerTool`, `sendMessage` and `sendUserMessage`; its isolated `pi --help` offers RPC and extension entry points. This is not evidence of a native hosted routine, a sender-key card, authenticated webhook receiver, remote exposure or detached delivery. An extension that starts a new server would introduce a new runtime and permission boundary, not a projection of a proven host capability.

Run the executable hold check at the repo root:

```sh
python -m unittest discover -s tests -p test_integration_engineering_kit.py -k test_pi_is_a_skills_only_native_package -v
python -m unittest discover -s tests -p test_integration_engineering_kit.py -k test_plans_cover_all_reviewed_sources_and_bind_catalog_implementation -v
```

Expected: the catalog marks `make-bot-ui` adapter-required, actual Pi package build omits that Skill, the manifest exposes only Skills, and the receipt does not activate Hooks, MCP or roles. The original standalone hold check passed 1/1 before consolidation; it is now consolidated into the existing integration suite. A test-only in-memory mutation setting the capability to packaged failed at the gate assertion, as expected. No vendor bytes or catalog gates changed. Existing native temporary-HOME Pi lifecycle test also passed 1/1 with package discovery and removal; it finds exactly the packaged set, not the withheld Skill. See `AZHOU_TEST_PI=/absolute/path/to/pi python -m unittest discover -s tests -p test_integration_engineering_kit.py -k native_pi_package_lifecycle_and_project_trust -v`.

Before promotion, establish an actual supported endpoint with explicit authorization, separately reviewed key provisioning/storage with no secret in browser or conversation, strict schema/authentication and bounded replay/cancellation semantics, and an independently authorized route that triggers the selected agent. Require positive and negative tests using a disposable project and synthetic payload, including denied credentials, invalid action, duplicate delivery and no writes after cancellation. Loopback HTML/HTTP transport alone would not prove the routine wakes or handles the payload. External exposure is always a separate explicit user-approved operation, not a package installation side effect. No real routine, server, public bind, Tailscale, credential, or provider was accessed during this check; no native support claim is made.
