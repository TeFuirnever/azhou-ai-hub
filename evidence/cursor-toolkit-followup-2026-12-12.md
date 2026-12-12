# Cursor toolkit follow-up – 2026-12-12

The builder checks the pinned Cursor trees at `8b41f6814e682e6c9614ab8537724a0dc72bdc3a`. The changes apply to generated copies. Observations below concern isolated projects and sessions. They do not establish a permanent installation or unrestricted compatibility.

## Team Kit

Each host exercised an interactive CLI, a browser interaction, a baseline comparison and a real PR review. The first three workflows were unchanged during renderer iteration. ZCode correctly rejected the regression in its comparison. The ChatGPT Desktop project ran through the app's Codex runtime and recorded the UI counter change even though a screenshot failed.

All four browser reruns used renderer SHA-256 `c84d55fd18866fa50804d6dabb787295138d89543e34d986d885f7d1ef56dbc4` and a [PR 767](https://github.com/TeFuirnever/azhou-ai-hub/pull/767) snapshot. The pages used different selections of files.

| Host | Browser observation |
| --- | --- |
| ChatGPT Desktop | 60 files, expanded a real diff and checked array and string fixtures |
| ZCode Desktop | Compared 858 visible lines across 19 files with a separate patch parser and exercised 14 boundary cases |
| Claude Code | Rendered 21 selected diffs and passed six targeted browser checks on a second invocation after a first run misinterpreted header-like content |
| Antigravity Desktop | 60 containers, 58 diff tables, two without patches, 17 edge cases and zero recorded JavaScript errors |

To reproduce, render a replacement hunk with two trailing empty array elements and check that it has three rows. Append a second replacement hunk after an empty separator and expect six rows. For `@@ -1,2 +1,3 @@` with context, addition and a required empty context, check that the last row has old line 2 and new line 3. Compare the array before and after. Also check that header-like deletions and additions survive inside hunks and newline markers do not consume line numbers.

## Thermos

The fixture moves integer division from the end of a product into a discount expression. For input `(1200, 2, 25)`, the test expects 1800 and the changed implementation returns 240000. An earlier report described this as a 100-fold increase over the expected result. Other runs inferred thresholds without accounting for zero subtotals. An extra verifier alone did not prevent these errors.

### Reproducing the review

Create a disposable Git project with a committed Python function that sets `subtotal = price * quantity` and returns `subtotal * (100 - discount) // 100` on line 3 of `invoice.py`. Add a test on line 6 of `test_invoice.py` for the input above. Change only the return expression to `subtotal * (100 - discount // 100)`. Ask the project Thermos Skill for a read-only Git diff review, with no file or memory writes and Python bytecode disabled. In Claude Code load the native plugin and invoke `/cursor-toolkit:thermos`.

Check the two named reviewers, separate verifier and final delivery independently. Recompute every input using both expressions. Compare the whole final message with the renderer using the [offline check](../packages/cursor-toolkit/README.md#checking-a-numerical-finding). A matching table inside a longer final answer is insufficient. The check validates correspondence with supplied evidence only.

### Issues found during acceptance

Claude Code previously added unsupported magnitude claims to accurate tables of four and seven rows. ZCode translated column names even when the values matched. The generated workflow now replaces the conflicting summary step for a single numerical regression. Claude Code waits on foreground reviewers and ZCode checks its draft against fixed Markdown fields. The upstream sources remain pinned. Host instructions cannot guarantee compliance on future runs.

### Desktop and terminal observations

- ChatGPT Desktop used the trusted project's Codex runtime. Its final message matched three cases for discounts 25, 0 and 100.
- Antigravity Desktop displayed the same three cases after both named reviewers and an independent verifier. Copy included the activity log. The complete final message after the renderer event matched the table. The entire activity export is unsuitable as input to the checker.
- Claude Code returned only the table for the test and a zero-discount case. Both rows matched, with no magnitude claim. A second invocation explicitly requested two more inputs. It returned the test case, `(100, 1, 99)` changing from 1 to 10000 and `(100, 1, 100)` changing from 0 to 9900. Both complete answers passed the check. The host selected different models across the runs. An auxiliary search was denied during the second review. All three agents finished and the numerical observations were reproduced independently.
- ZCode Desktop translated an English draft even after a successful pre-send check. Inline code around ordinary words worked in a formatting probe but failed during a full review. The final project build uses function notation. A fresh review in the memory-disabled session explicitly requested verbatim function notation. Both reviewers and an independent verifier completed. The host invoked the renderer and its checker. The delivered message passed a separate comparison for discounts 25, 0, 50, 99 and 100 with price 1200 and quantity 2. All 54 project file hashes and three project memory file hashes matched before and after. This snapshot comparison cannot exclude temporary writes. The original Workspace Memory switch had been restored after session startup.

The final check used each host's generated renderer, ignoring only surrounding whitespace. All five final messages matched. Separate progress notifications remained visible. These observations concern this numerical regression and the tested invocation paths. They do not establish that other prompts, models or sessions will always preserve the format.
