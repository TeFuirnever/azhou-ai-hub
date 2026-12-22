# Pi Workbench inline layout

Experience review: Pi 1.11.0 on macOS rendered one compact Workbench row below the editor at 130, 80 and 46 columns; the native model footer remained visible and a Unicode chat reply rendered intact.

Two disposable project and Pi profiles used the same localhost OpenAI-compatible response (7 output, 30 of 120 input tokens cached). No online provider or daily profile was used. Timings differ between runs by design.

- **Previous**, main `379aa7c6`, 130 columns: `Super Workbench · 0.04 s · 7 output tokens · 169.6 tok/s (whole turn) · Cache hit rate (latest request): 25%`
- **New**, 130 columns: `Workbench  Turn 0.04s, 163.4 tok/s   Cache hit rate (last request) 25%`
- **New**, 80 columns: `Workbench  Turn 0.04s, 175.3 tok/s   Cache hit rate (last request) 25%`
- **New**, 46 columns: `Workbench  Turn 0.04s, 165.6 tok/s`

Gemini Neon (Medium), via Antigravity CLI 1.6.1, reviewed synthetic text, not a live screenshot. It flagged the vertical bar and the slash between timing and rate. The resulting row uses white space and a muted comma instead, keeps the measurement scope and standard unit, and omits the whole cache group when it does not fit rather than adopting abbreviations. Native captures above are separate from that consultation.

The native Pi package can still be installed twice without duplicate registration, disappears from untrusted projects, and survives the existing upgrade, rollback, and removal sequence. Unit tests exercise missing usage, measured zero, small positive rates, width changes and session isolation. The widget keeps only ASCII text before applying Pi's theme; a Unicode chat fixture exercises neighboring native layout rather than relying on a custom Unicode-width implementation.

Negative controls: the old smoke test passed despite a forced widget in both trust-denied and post-removal scenarios. The corrected test rejects each leak independently, while the unmodified native lifecycle still passes.
