# Pi Workbench inline layout

Experience review: Pi 1.11.0 on macOS rendered one compact Workbench row below the editor at 130 and 46 columns; the native model footer remained visible and a Unicode chat reply rendered intact.

Two disposable project and Pi profiles used the same localhost OpenAI-compatible response (7 output, 30 of 120 input tokens cached). No online provider or daily profile was used. Timings differ between runs by design.

- **Previous**, main `379aa7c6`, 130 columns: `Super Workbench · 0.04 s · 7 output tokens · 169.6 tok/s (whole turn) · Cache hit rate (latest request): 25%`
- **New**, 130 columns: `Workbench  Turn: 0.04 s / 170.2 tok/s  |  Latest request cache: 25%`
- **New**, 46 columns: `Workbench  Turn: 0.04 s / 163.5 tok/s`

The native Pi package can still be installed twice without duplicate registration, disappears from untrusted projects, and survives the existing upgrade, rollback, and removal sequence. Unit tests exercise missing usage, measured zero, small positive rates, width changes and session isolation. The widget keeps only ASCII text before applying Pi's theme; a Unicode chat fixture exercises neighboring native layout rather than relying on a custom Unicode-width implementation.
