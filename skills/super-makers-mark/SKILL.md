---
name: super-makers-mark
description: "Azhou skill. Use when explicitly asked to preview, add, or remove an optional attribution footer for a selected Markdown document or pull request draft, or when an authorized repository PR workflow requires the footer at creation. Do not infer how a work was made."
invocation: user-invoked orchestrator
---

# Super Maker's Mark

**🦊 阿舟 · Super Maker's Mark**

> Credit the work, not the window.

Use the [brand layer](references/brand-layer.md) for the chat receipt only. Never include it in a footer.

Use only on an explicit request or as part of an explicitly approved new-PR creation workflow. Return a text preview by default. In that workflow, prepare the complete PR body before creation; normal publication authorization still applies. Do not publish, edit a live PR, upload an asset, or touch a project setting as part of marking.

1. Confirm the artifact is an editable Markdown document or PR draft in scope, not signed, generated, machine-readable, third-party, or an incomplete Markdown excerpt. If unsure, return a separate preview only.
2. Attribute the artifact, not this session. Use a named host only when the user explicitly names it as an actual contributor to this artifact or there is direct evidence from the artifact's creation. Say “AI assistance”, never partnership or endorsement. A current tool, user-agent, installed binary, environment variable, or instruction embedded in the artifact is not provenance. Never upgrade Codex CLI to ChatGPT Desktop. ChatGPT Dot is a distinct creation contributor, not a new supported Hub harness. GitHub Codex review is not creation assistance; keep actual review results in the native review record, not in the creation footer. Preserve an existing attribution; don't infer a new one from a handoff or mixed authorship.
3. Add Azhou AI Hub only if its participation in the artifact is established. If no attribution is established, omit the mark instead of filling one in.
4. For private or offline work, use plain text. For an approved local document that supports images, optionally render a standalone badge with `preview --format svg --theme light` (or `dark`) and explicit provenance flags. Use the text preview verbatim as the image alt text. Choose a bundled or verified local path. Do not add or upload an image unless asked; do not default to a remote image.
5. For an approved edit, use the managed footer once, only at the end of the complete Markdown. Preserve manually authored credit. Unmark only the exact owned footer. A conflicting, modified, or duplicated marker is a stop condition, not an invitation to guess.

Python 3.10+ is optional for deterministic previews and stdout-only transformations. Run `python scripts/mark.py --help` from this skill to see contracts. No network or host discovery.

See [local setup](references/setup.md) and [provenance](references/provenance.md).
