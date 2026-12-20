# Harness adapters: one core, one selection point per runtime

Status: accepted direction; Pi is an implementation target, not a full support claim.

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

1. Extract the smallest contract from the real Skills discovery behavior. Run the same contract cases for Pi: all selected exact project paths, denied project trust when the host exposes it, duplicate/shadowed entry diagnostics, receipt-owned uninstall, and unrelated Skill preservation. Keep existing Hub lifecycle logic unchanged.
2. Wire one named read-only reviewer per host, then the Kit's explicitly enabled roles. Test wrong receiver, no result and stale receipt. Keep absent or denied routes explicit.
3. Wire Workbench to native events and the native session surface. Compare a real completed turn, a missing metric, and A → B → A switching before claiming support. Turn off listeners when the adapter unloads.
4. Migrate an existing host only when changing that capability, with old/new contract parity. Do not rewrite working adapters to make every directory match this design.

This direction does not change default host permissions, formally release a package, or authorize changes to installed daily profiles.

## Evidence or gaps

- Pi 1.10.0 on macOS: [canonical discovery, three invocations and a managed uninstall](../../evidence/pi-foundation-host-check-2026-12-13.md). Native named review, Kit roles, Workbench metrics and UI, Hooks/MCP, Windows and Linux are not yet validated.

### ChatGPT Desktop Workbench source migration

- Current compatibility adapter: the bound thread is resolved against local rollout files and may consult the desktop SQLite index. Neither format is treated as a public contract. That lookup stays outside turn summarization; this iteration does not replace or broaden it.
- This change preserves legacy readings exactly. A synthetic replay reproduced a late tagged count overwriting the running turn. Do not change attribution or deduplication until the source contract distinguishes active-turn readings, retries and duplicates; skipping foreign readings alone regressed legacy untagged replay across turn boundaries.
- The [Codex App Server](https://learn.chatgpt.com/docs/app-server) documents turn and token-usage events for its clients. The [MCP panel entrypoint](https://developers.openai.com/plugins/build/extensions) documents how a thread panel opens, not access from that panel to the desktop-owned App Server event stream. An App Server owned by a different client does not establish access to the active Desktop thread.
- The [hooks contract](https://learn.chatgpt.com/docs/hooks#common-input-fields) explicitly calls its transcript format unstable. A host-supplied transcript path alone therefore is not a stable replacement. The documented `PostModelRequest` hook is an opt-in candidate for per-attempt token counts; it does not establish whole-turn elapsed time, first-token latency, or native delivery on the supported Desktop build.
- On macOS with ChatGPT Desktop `26.1215.41732`, the bundled `codex-cli 0.179.0-alpha.5.1` generated its App Server schema offline. `ThreadTokenUsageUpdatedNotification` requires `threadId`, `turnId`, and `tokenUsage`. The nested `ThreadTokenUsage` requires `last` and `total` and includes an optional `modelContextWindow`. `Turn` has a `durationMs` field. Neither schema defines an explicit time-to-first-token field. These fields are protocol evidence only: `thread/read` is not a subscription, and the presence of the event does not show that a plugin panel can receive it for the selected Desktop thread. No user conversation or installed plugin was accessed during this check.
- Replace the compatibility adapter only after proving a documented active-thread binding and observing which fields the host supplies. Scope the replacement to that thread without enabling hooks implicitly, launching a second session, or falling back when the replacement cannot supply a capability. Test A → B → A, old terminal events, and unknown versus zero before declaring parity.
