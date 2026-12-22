---
name: pr-review-canvas
disable-model-invocation: true
description: Render complete saved pull-request diff and review-comment pages to offline local HTML. Use when the user requests a review canvas from a captured PR snapshot.
---

# PR Review Canvas for Pi

This is the offline artifact workflow adapted from Cursor Engineering Toolkit. It does not fetch a PR, post comments, start a server, or run a separate reviewer.

Use a snapshot the user supplied or already approved collecting. If you only have a URL, hand off evidence collection explicitly; do not fetch it from this Skill. Match one PR and revision across its metadata, file pages and review-comment pages. Do not claim a complete review if a patch is absent or a snapshot is stale.

Pass one UTF-8 JSON object on standard input to `python3 <skill-directory>/render_pi_review_canvas.py /absolute/path/to/review.html`. Use a new output path chosen for this task. Schema:

- `title`: PR title; `changed_files`: exact total file count; `review_comments`: exact total review-comment count. Use the recorded metadata totals, not the length of downloaded pages.
- `files`: array of saved file pages, each an array of objects with `filename` and `patch` (string or null).
- `comments`: array of saved review-comment pages, each an array of objects with stable integer `id` and string `body`.

Keep all page boundaries. A truncated or repeated page fails instead of writing a partial canvas. Return the local HTML path; no upload, hosting, or browser launch is needed. The page displays saved data, not independent review findings.
