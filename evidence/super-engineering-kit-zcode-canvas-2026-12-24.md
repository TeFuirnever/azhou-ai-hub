# ZCode offline PR Review Canvas

2026-12-24; macOS; bundled ZCode CLI 0.18.4. Baseline main:
`7e209c60463238a2057673621bb8283ddeb5c358`.

The shared Engineering Kit catalog projects one additional existing Toolkit
Skill, `pr-review-canvas`, into ZCode. Its six files are built by the existing
portable adapter; the renderer source and upstream license are unchanged.
The native name is `super-engineering-kit:pr-review-canvas`.

The native CLI, with an empty disposable HOME and no credentials, validated
the built marketplace plugin, installed it, listed exactly 32 qualified names,
matched the installed file bytes and modes, repeated the install, disabled
and enabled the plugin, then uninstalled it and removed the marketplace.
No agents, hooks, MCP servers or commands were registered.

The packaged renderer was executed directly for both Pi and ZCode with two file
pages and two review-comment pages, three distinct file names (one missing
patch), and HTML special characters. It rendered local HTML, preserving the
two easily confused filenames and escaping review text. Each host rejected
four truncated or repeated page sets without creating an artifact. Headless
Chrome opened each local HTML file and displayed both diffs and escaped
review comments. The fixture uses saved synthetic pages; it requires no
GitHub fetch, model invocation, publication or browser server.

Four-host baseline/candidate file hashes and modes were compared. Codex 691,
Pi 602 and Antigravity 83 files were unchanged except their catalog-bound
build receipt. ZCode 44 -> 50 files added exactly the six Canvas files
(SKILL.md, renderer, Python entrypoint, style, template, license) and changed
only the build receipt among its previous 44 files. No files were removed.

Reproduce the native and artifact checks using the installed host binaries:

~~~bash
AZHOU_TEST_ZCODE_CJS=/absolute/path/to/zcode.cjs python3 -m unittest discover -s tests -p test_integration_engineering_kit_zcode.py
AZHOU_TEST_CHROME=/absolute/path/to/chrome python3 -m unittest discover -s tests -p test_pi_review_canvas.py
~~~

This is native CLI package lifecycle and real offline artifact evidence, not
ZCode Desktop invocation, project-scoped installation, live model behavior,
or independent review. The previous [31-Skill receipt](super-engineering-kit-zcode-2026-12-23.md)
remains historical.
