---
name: delete-comment
description: Audit source comments, remove redundant or stale notes, record design decisions, and ratchet down legacy comments. Use when explicitly asked for /delete-comment or $delete-comment in this checkout.
disable-model-invocation: true
metadata:
  internal: true
---

# Delete comments

1. Use the requested files or section. Default to Hub-maintained source throughout the checkout. Read the [comment ratchet](../../../docs/decisions/source-comment-ratchet.md) and run the lint command with `--inventory` to enumerate original file and line spans. Confirm source ownership and provenance before editing.
2. Read the surrounding code, consumers, tests and existing decisions. Review each prose comment against the following actions:

   | Category | Action |
   | --- | --- |
   | Tautology | Delete a restatement of the code. |
   | Excuse | Delete the justification for a concrete workaround and file or reuse an issue for the underlying fix. Include the current behavior, location and acceptance criteria. If issue filing lacks authorization or fails, report the pending issue. |
   | Stale | Delete a claim that no longer applies. |
   | Decision Record | Capture the current constraint, decision and rationale in the governing ADR. Verify it against the current implementation before deleting the comment. |

3. Preserve executable and tooling directives, legal notices and strings such as Python docstrings. Record the reason for each retained directive separately. Avoid instruction-bearing changes in generated or vendored files without explicit scope and the relevant provenance contract.
4. Remove only comment tokens and the whitespace they leave behind. Compare the meaningful syntax before and after when the language permits it. Prune exact baseline entries when removing a grandfathered comment. Do not increase the baseline to accept a new comment. For a new source type, extend the lexer mapping and test real comments alongside comment-like strings. Keep the initial baseline and any scope expansion reviewable.
5. Run the [repository verification gate](../../../AGENTS.md#verification) and applicable component checks. Report the original locations by category, issue and ADR links, actual standalone lines removed, inline comments removed, remaining directives and the estimate for any deferred scope. Count standalone lines separately from inline comments, which leave the code line in place.
