# Harness adapters: one core, one selection point per runtime

Status: accepted direction; Pi and DeepSeek Harness are implementation targets, not a full support claim.

## Decision

Select the host once at the entry that already knows its identity. An explicit, allowlisted factory maps the host ID to a thin adapter. Do not probe several installed hosts and activate one implicitly. Keep a registry in each runtime composition root that needs one; do not create an extra service or cross-runtime factory just to share a name.

Use narrow contracts per capability. A Skill-only host does not implement placeholders for telemetry, dispatch, or extension installation. A missing capability returns an explicit unsupported result. It never substitutes another host, enables an integration, or pretends an operation ran.

| Capability | Shared owner | Adapter responsibilities |
| --- | --- | --- |
| Skills and Foundation | Canonical Skill directories; existing setup/Doctor/receipt lifecycle | Resolve the project Skills root and report actual host-visible paths and scope. Project trust stays with the host. |
| Agent Cast | Bounded review request, current-request receipt, explicit not-dispatched outcome | Use a supported native named reviewer route, prove receiver/permission scope and tie its return to this dispatch. No fallback provider or implicit dispatch. |
| Super Engineering Kit | Component selection, upstream identity, provenance, collision policy, reviewed plan | Emit the host-native layout and explicit project role registration. Do not duplicate component sources or silently enable Hooks/MCP. |
| Super Workbench | Existing shared presentation and metric definitions | Transform public turn/session events into comparable counters and timing, then expose them in the same session through a native host surface. Missing is not zero; no private storage scraping. |
| Hooks and MCP | Opt-in capability policy, ownership and rollback evidence | Translate only the needed registrations, preserve scope, and remove only the entries this installation owns. An MCP tool and an MCP panel are distinct capabilities. |

## State and actions

In Cast and Workbench, subscriptions live in the adapter; the shared reducer accepts only events for the active request or session. A stale generation does not replace a newer one. Close an adapter by releasing its subscriptions. Do not introduce a global event bus.

Foundation and Kit follow Command / Plan-Apply: validate the reviewed inputs at apply, and use receipts to constrain reversal. Reuse the same lifecycle instead of giving each harness its own installer.

## Landing order

1. Extract the smallest contract from the real Skills discovery behavior. Run the same contract cases for Pi and DSH: all selected exact project paths, denied project trust when the host exposes it, duplicate/shadowed entry diagnostics, receipt-owned uninstall, and unrelated Skill preservation. Keep existing Hub lifecycle logic unchanged.
2. Wire one named read-only reviewer per host, then the Kit's explicitly enabled roles. Test wrong receiver, no result and stale receipt. Keep absent or denied routes explicit.
3. Wire Workbench to native events and the native session surface. Compare a real completed turn, a missing metric, and A → B → A switching before claiming support. Turn off listeners when the adapter unloads.
4. Migrate an existing host only when changing that capability, with old/new contract parity. Do not rewrite working adapters to make every directory match this design.

This direction does not change default host permissions, formally release a package, or authorize changes to installed daily profiles.

## Evidence or gaps

- Pi 1.10.0 on macOS: [canonical discovery, three invocations and a managed uninstall](../../evidence/pi-foundation-host-check-2026-12-13.md). Native named review, Kit roles, Workbench metrics and UI, Hooks/MCP, Windows and Linux are not yet validated.
- DSH: the official [0.3.0-rc.1 release](https://github.com/deepseek-ai/deepseek-harness/releases/tag/dsh-v0.3.0-rc.1) is a prerelease. Its [Skills subsystem](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.3.0-rc.1/docs/subsystems/skills.md), [named reviewer allowlist](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.3.0-rc.1/packages/subagent/tool-subagent/src/index.ts), [session events](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.3.0-rc.1/docs/subsystems/session.md) and [native client extension slots](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.3.0-rc.1/packages/preset/agent-preset/skills/dsh-doc/references/ui-plugin.md) are source-verified candidates, not Hub integration receipts. Current Desktop/Windows evidence is still missing.
