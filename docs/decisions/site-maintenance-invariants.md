# HUB-MAINT-004 — Preserve site motion, navigation, and verification contracts

**Status** Recorded 2026-11-29

## Interaction

- Use easing with a gentle start and settle for geometry changes such as disclosure resizing and anchor movement. Opacity and state changes can respond faster. Keep resting underlines legible. The shared hover feedback curve controls how the underline responds to a pointer. Use paint-only elevation to avoid jumps when WebKit tears down opacity layers.
- Confirm anchor arrival once and fade the cue if interrupted. Confirm a distant arrival in place so the cue does not sweep across unrelated content. With the header indicator active, give it sole responsibility for the hover fill.
- Keep focus rings above neighboring borders. Inset rings on full-cell links and headings that are flush with their edges. Keep the decorative pendant inside the demo grid. Custom cursors apply to fine pointers and yield to system cursors in forced-colors mode.
- Allow native fragment and history restoration to run through `pageshow`. Storage can be denied. Only reuse the immediately preceding listing after checking its identity. When article contents collapse, move focus to preserve keyboard users’ place. A viewport resize respects an explicit contents preference.

## Verification

- Use a fresh headless browser process, profile and context. Use CDP for real input and permission boundaries. Override pointer capabilities for runners without hardware input using Chromium’s fine-pointer and hover bitfields. Exercise the wide and narrow desktop layouts. Use real tab traversal and CDP DOM queries to verify focus order and no-JavaScript behavior.
- Observe the Pagefind worker before resuming it to capture actual WASM and index traffic. Use a term from a built article body that does not occur in catalog metadata when possible. This exercises the built content index independently of editorial IDs, article counts and output filenames.
- Serve the actual build at its Pages project prefix and keep missing resources as 404s. Derive expected routes from public metadata so a missing artifact cannot disappear from discovery. Use a strict XML parser against the actual HTTP body and check serialized RSS entities directly because the HTML DOM parser accepts malformed XML and does not decode every XML attribute entity.
- Render the production templates and computed feed routes in unit tests. Execute production handlers in the VM with controlled browser boundaries. Native disclosure keyboard behavior, permissions and layout retain separate browser coverage. The VM copy listener awaits a promise from the test realm. Include both copy handlers on the homepage to cover cross-binding, expiry of a previous success state and a fast success avoiding a stale pending state.
- Supply only the browser properties missing from the library DOM fixture. The production script retains search, filtering, draft and history logic. The fixture substitutes the Pagefind API via the rendered form’s index path. Real layout and navigation remain browser checks.
