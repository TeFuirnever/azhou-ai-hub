# Super Maker's Mark candidate

This folder holds development and verification material for [Super Maker’s Mark](../../skills/super-makers-mark/SKILL.md). It does not turn on any host features. The mechanism reference is DeepSeek Harness's optional artifact badge provider (source pin `9e7a095561`). No provider code or graphic was copied.

Run `PYTHONDONTWRITEBYTECODE=1 python3 benchmarks/super-makers-mark/test_mark.py` from the checkout. Open [preview.html](preview.html) for an offline comparison. The PR and document fixtures contain synthetic attribution. The demonstration SVG is original provisional artwork, not an approved Hub catalog scene.

The helper reads a reviewed Markdown snapshot and writes a proposed result to stdout. Never redirect stdout to the input file. It does not validate arbitrary document format or provenance; the caller must confirm both before requesting a transformation. The fixtures prove text behavior and narrow ownership, not GitHub rendering, asset approval, or harness-native invocation. The creation-body regression proves the exact English ChatGPT Dot label, unknown-origin handling, and rejection of a GitHub Codex review label as creation provenance. See the maintainer [PR creation workflow](../../CONTRIBUTING.md#pull-request-evidence) for publishing and read-back, which are not performed by the formatter.

The repository is the only maintained distribution source for this candidate. An earlier isolated-package check proved byte-identical builds, Claude Code and Pi discovery, add and deduplication, and byte-exact removal. Local ZIPs and the preview packager were retired after that check.

The later visual preview supports `preview --format svg --theme light|dark`. The default is still text; the image features no external references. See the [local Markdown example](fixtures/local-badge.md). Chrome rendered ten samples (five named hosts × two backgrounds) with no label clipping. The isolated candidate rendered the dark reference byte-for-byte.
