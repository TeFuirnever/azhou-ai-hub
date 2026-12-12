# Super Engineering Kit native candidate check

Both local builds used Hub commit `085ca6f30ff5e460e71eb0e0b4902cad93db689a`
(tree `be7c92f887890e26b494d28224236878500d3e13`), Kit 0.1.0, and a
disposable macOS invoice fixture. No daily plugins were replaced. Neither
this check nor the release manifest publishes artifacts.

| Host | Build input fingerprint | Package file-content inventory SHA-256 |
|---|---|---|
| Codex | `b7939f69d2a225cd96f01c2d810e2c5cb6ac0efdc169159c83d6333d284a7430` | `96e442a8e79c3d592104b07dc5cac5c2423ff77d84325842cb5a6fe21030cfb8` |
| Claude Code | `f61e192d4caf8038baee165680847f37ae95402d7b2cb62636a53577b6874126` | `e66ccfadf3f59ceecf457aa101ac5c171adc8b5b29fd411d7ecbf2d5422fbc9a` |

The last column hashes the compact JSON array of sorted relative paths and
individual SHA-256 values for all 691 files in each host package. It is not
the hash of an archive or an assertion about filesystem modes.

- **Codex 0.177.1:** The explicitly activated project role issued one native
  `cursor-toolkit-thermo-nuclear-review-subagent` dispatch; the receiver ID was
  tied to its native start and completion. The parent waited and reported
  `invoice.py:3`, with 1800 expected and 240000 actual for `(1200, 2, 25)`.
  The native trace identified the requested role and receiver. This tests one
  project role, not invocation of every role or installation migration.
- **Claude Code 2.1.346:** Two named Toolkit reviewers each opened their
  corresponding Toolkit rubric inside the combined package. Parent tool IDs
  linked both child reads and both successful handbacks. A third independent
  verifier also completed. The entire final answer passed the packaged
  renderer's `--check` with independently recomputed cases:
  `(1200, 2, 25)` changed from 1800 to 240000 and `(1200, 2, 0)` from 2400
  to 240000. A separate restricted-permissions attempt denied rubric reads
  and is not evidence for this result.

The fixture is the invoice calculation from the [Toolkit follow-up](cursor-toolkit-followup-2026-12-12.md).
The evidence is specific to these hosts, build inputs, and this synthetic case.
