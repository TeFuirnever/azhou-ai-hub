# HUB-MAINT-007 — Preserve CI, benchmark, and tool behavior

**Status** Recorded 2026-11-29

## Build and release

- An unresolvable diff or a manual CI run takes the full gate. Classify changed paths with rename detection disabled so moving a source file into documentation cannot hide its removal. Required policy and unit checks keep running for documentation changes. An explicitly green docs-only detector can permit a platform skip. Windows verification retains its Required gate. [Windows CI evidence](../../evidence/windows-ci-receipt-2026-09-09.md)
- Annotated tags advertise both the tag object and its peeled target. The draft release helper accepts an absent remote tag only when the exact query reports absence. Verify the tag target again after draft creation because the two operations cannot be bound atomically by the helper. Preserve the tag during recovery. [Release helper](../../scripts/draft_release.sh)
- CodeQL respects the pstack quilt boundary between upstream source and generated harness trees. The adopted package and generated copies keep their established ownership. [Integration provenance](../integration-provenance.md)

## Evidence and output

- Benchmark reports bind the same normalized case data that verification evaluates. Blank holds, boolean attempt numbers and non-string reviewer identities cannot pass. Positive reference fixtures and explicit sandbox holds exercise both verdict paths. Geometry receipts bind the exact fixture bytes.
- The Session Insights benchmark creates disposable fixtures at run time. An unfamiliar populated store still holds. Damaged cached entries are reparsed, and roast tone uses the same numerical results. The recorder distinguishes executable invocation from text that only names a script, including Python list-form subprocess calls. Use absolute module and target paths when the child changes directory. A FIFO belongs in a writable workspace when the recorder inside the observed process cannot open it in the evidence tree. Restore Windows file writability before removing fixtures. Git Bash is the documented Windows entry for POSIX benchmark scripts.
- Foundation setup emits its schema discriminator early. Some harnesses encode command output inside JSON string values. Decode nested structured results without treating prose or negative-test output as an outer parse failure. Child status and the aggregate verdict govern marked gate sections.
- Architecture documents published outside the Skill cannot use packaged template links as relative references. Materialize those selectors as text. Preserve changelog, optional requirement tracing, and explicit skipped status when the site cannot render PlantUML.
- The Source Library collector gets identifiers from the publisher’s Next.js data because the visible cards are buttons. ELI5’s character coverage recognizes CJK ideographs and extensions, Kana and Hangul.
- Seal Session Insights output permissions after overwriting an existing file. Store cache data in the invoking project’s ignored state with per-file metadata and aggregate fields only. Use a hash for the first prompt and bypass the cache when excerpts require the original text. Invalid cache fields force reparsing. Codex statistics use the supported user session records and skip injected or delegated messages. The adapter has no verified API error marker. Reflection requires previous reports as explicit evidence and publishes relative to the pinned directory without replacing another report.
- Benchmark and Skill command output uses UTF-8 regardless of the host console codec. Repo Pedant keeps read-only startup free of bytecode writes, retries only lock contention, distinguishes omitted data from explicit null and requires a majority of all judges. Read live rows before archives because publication can move rows between those surfaces. Observational Git disables hooks even with a private index and selects a temporary directory without a writability probe.

## Drawing and cursor constraints

- Keep the cursor sprite variants aligned with the approved face, camera angle, hotspot and frame selection. Short corner arcs preserve the silhouette at 1x. AppKit reverses the Quartz Y coordinate for display placement. The motion tests pin the CSS ease-out midpoint and the accelerated timestep.
- Excalidraw checks rotated and point-based geometry. Geometry audits leave intentional intra-icon composition alone. Normalize library IDs and seeds, preserve pressure samples when scaling coordinates, rebase points without changing absolute geometry and remove references outside loaded elements or to stripped labels. Honor the library’s merged group boundary.
- The offline SVG renderer uses the documented sketch and font fallbacks. Preserve manual line breaks and fit wrapped words within the label bounds. Match the official font-family mapping and wait for injected fonts to settle. An official SVG embeds faces only for text families it uses. Xiaolai covers CJK behind the primary Virgil face. Single-file subsets bypass the multi-font merger. Use the documented element schema for scene conversion.

[Repository verification](../foundations.md#commands) · [Excalidraw setup](../../skills/super-excalidraw-diagram/references/setup.md)
