# Build the offline Mermaid converter

This development-only recipe rebuilds the parser bundle without changing the export engine or fonts. The runtime bundle and its license copies are in the Skill's vendor directory.

The lock deliberately overrides the converter's Nano ID dependency to 6.0.2. Keep the patched version and its license together.

Copy this folder into a scratch directory, then run:

```sh
npm ci --ignore-scripts
npm run build
```

Compare the generated `mermaid.esm.js` against the SHA-256 in the [package receipt](../../../skills/super-excalidraw-diagram/references/vendor/mermaid-provenance.json). For source updates, verify the official npm release and immutable source commit, compare the bundle's actual runtime inputs, and keep their licenses verbatim. Do not copy the build's `node_modules` into the Skill.

Run `test_excalidraw_mermaid.py` with the locked renderer environment and Chromium. Recheck native shapes, labels, image-backed types and a rejected input; then render and export the converted scene with the [normal offline gates](../../../skills/super-excalidraw-diagram/references/setup.md).
