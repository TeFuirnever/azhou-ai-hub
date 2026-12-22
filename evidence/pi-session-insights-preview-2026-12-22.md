# Pi Session Insights snapshot preview · 2026-12-22

Base: `da1b45467b52a1a7683b3687c2957cd41cf10c3a`. Source inspected: the installed `@earendil-works/pi-coding-agent` 1.11.0 package, `dist/core/session-manager.d.ts` (v3 header, entry and parent relationships), `dist/core/session-manager.js` (directory, filename and persistence), and its pinned `@earendil-works/pi-ai/dist/types.d.ts` (assistant stop values). Host: macOS 27.3/arm64.

- Before implementation, the new regression suite failed because the CLI rejected `--harness pi`. The targeted suite now passes with synthetic input. No local Pi transcript directory was read.
- The installed native Pi SDK's `SessionManager.create` and `appendMessage` wrote one v3 session in a disposable explicit `/tmp` root. Hub's shared CLI reported one session, one user turn and one assistant message, rendered the Markdown report, and omitted the synthetic prompt. No provider or account was used.
- Synthetic cases verify known stop reasons, one interrupted marker per turn, opaque labels, ignored token totals, no prompt excerpts or cache, exact project isolation even when Pi encodes two cwd values to one directory, and holds for unknown versions/types, malformed JSON, a duplicate ID, forks and symbolic link inputs. The unqualified `all` command still does not look for Pi.

This is proof of a bounded snapshot reader, not evidence about existing user stores, forked history, safe concurrent writers, or an installed extension. It does not change reflection or the user's Pi settings. Do not generalize support beyond the [explicit opt-in contract](../skills/super-session-insights/references/report-contract.md#pi-v3-opt-in).
