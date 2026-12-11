# Provenance and local boundary

Repository-wide notice and the retained license copy live in [THIRD_PARTY_NOTICES.md](../../../THIRD_PARTY_NOTICES.md) and [Diagram-Design-MIT.txt](../../../LICENSES/Diagram-Design-MIT.txt).

## Imported source

| Field | Locked value |
|---|---|
| Upstream | `https://github.com/cathrynlavery/diagram-design` |
| Immutable commit | `d7b0176d7e60c6f2ff54067991491ac7622c81fb` |
| Upstream path | `skills/diagram-design/` |
| Upstream `SKILL.md` SHA-256 | `0f8159717762225aad4f8aec9162ffecd1ad19f12f41157c5874dfc047017cc1` |
| Upstream `LICENSE` SHA-256 | `bb7e12e91fecef43024111123ff784cec6c485585561d8b552557c0173b3ed29` |
| Upstream `THIRD_PARTY_LICENSES.md` SHA-256 | `ad931154e2f91bf545fc9c442666a2159aa56c0af3cca0b7246e02c6efeab6ba` |
| License | MIT, copyright 2025 Cathryn Lavery |
| Upstream version | frontmatter metadata version `"2.6"` (recorded 2026-11-22) |

The upstream repository published no Git tags or releases as of 2026-11-22, so skill-standard §1.2 reports this adoption as having no formal stable release and pins the immutable commit at the `main` tip; `git rev-parse HEAD` and `git ls-remote` were compared on 2026-11-22 and agree at the pinned commit.

The capability baseline at the locked commit is the complete diagram pipeline: 51 visual types with the semantic-pattern → visual-type selection layer, the three-variant template skin system, `.drawio` / Mermaid / `.excalidraw` / PlantUML import through the four packaged extract scripts, the style-guide gate with its profile mechanism, the bundled reference corpus (70 reference pages) and example/template assets (242 HTML files), the eight packaged Python scripts (self-check, geometry verification, SVG/PNG export, the four import extractors), and the bundled third-party icon and font content (Tabler Icons, Simple Icons, log-z/logos, Devicon, Instrument Serif, and one-off Wikimedia/icepanel icons with trademark notes) declared by the upstream [`THIRD_PARTY_LICENSES.md`](../THIRD_PARTY_LICENSES.md), which ships with the package unchanged.

## Azhou-maintained adaptation

- vendors the reference pages, assets, scripts and licenses from the pinned commit; `SKILL.md` includes local guidance for file paths and skipped visual reviews (the upstream `SKILL.md` SHA-256 above identifies the unmodified source);
- narrows frontmatter to the neutral `name`, `description`, and `invocation` contract; the upstream `license: MIT` key and the `metadata.version "2.6"` field move into this record;
- adds the Azhou identity anchor, the brand protocol, and the stable receipt (`super-diagram-design.receipt.v1`);
- hardens `scripts/export_svg.py` (linear flat CSS rule scanner replacing `RULE_RE` to eliminate quadratic backtracking on unclosed comments/rules) and `scripts/self_check.py` (per-candidate `srcset` URL parsing, `data:image/svg+xml` rejection, and declaration-level `opacity: 0` fallback checks);
- adds [setup.md](setup.md) recording the Python 3 runtime baseline and the optional Playwright export/preview boundary that the upstream assumes preinstalled;
- adds this provenance record and the [upstream compatibility map](upstream-compatibility.md);
- compresses the frontmatter description's visual-type enumeration to representative types, and names the functional boundaries with `super-archify` and `super-excalidraw-diagram` in the entry description; the upstream name `diagram-design` keeps working as a trigger.

Classification: `faithful` — the full upstream capability is retained. The reviewed local packaging, hardening, and behavior-preserving cleanup are recorded here rather than described as byte-identical upstream source. Skill-standard §2.3.

### Dead helper removal

Remove only the two private declarations below, including their following blank lines, from the prior Hub package. A full tracked-tree name search found only their definitions. The active CSS rule parser and PlantUML endpoint validation are unchanged.

| File | Removed declaration | Prior Hub SHA-256 | Shipped SHA-256 |
|---|---|---|---|
| `scripts/export_svg.py` | `_css_blocks` (38 lines) | `d6891a70deb16bc0b6abf375c9eb152e79913cb9256d880a450ce45df7b8c849` | `33c01aa2f74c049417de21e63f6ad097849e74112941be07d1292cec614375e9` |
| `scripts/plantuml_extract.py` | `_quoted_or_token` (17 lines) | `d4c2fe72ed59b1f046aeea88adad7f2d94da7471e25ce2b616323f00cf61863c` | `a9721cd035a54e35593a90120f4e565a1df29182dfc7c8e728b57e6beb6c3e94` |

## Showcase record

The showcase scene landed through the governed azhou-scenes local candidate pipeline (2026-12-09, `backend: azhou-gen`, `execution_scope: local_candidate_only`, `article_16_9` mode, final profile tier): Qwen-Image-2.1 edit via the mflux engine adapter with the hash-locked canonical fox reference (SHA-256 `bb86cf0a9e80beee8647aeaae19506eb410d2fc19b4ba93c1ec0e2c4d1e0f8a2`) as the sole generation reference, anchor `04-code-review-rework` recorded observation-only (`used_as_image_gen_reference=false`) and mapped to a drafting-board focal-tile schematic scene, two seeds (41/43) at 1664x960, 40 steps, each seed carrying an independent preflight/dispatch/execution/postflight receipt chain (initial seed 43 timed out at 900s and succeeded on retry `s43-r2` with explicit 1800s timeout, run `df91581f91524dbd811fe0335881ff22`, raw SHA-256 `d3a1a7cd35c8541a050829534e1528fcb1f9d6f67a7d87cecff934ac5cf4ea06`, not selected). The approved candidate is `super-diagram-design-s41.png` (run `azhou-20261209T053004Z-super-diagram-design-showcase-s41`, local run `37116bb33550435783a6168cba93687f`, raw SHA-256 `a0f5d990e9251399e97e26d4988baaa2eb6ebfb9a1a04faf8bea8dc9dc4b2836`), approved by maintainer visual P0 (`go`, 2026-12-09); the selection artifact `p0-approval-s41.json` and full receipt chains remain Git-external in the maintainer candidate store.

The shipped `assets/skills/super-diagram-design-effect.png` is the metadata-sanitized copy of that candidate (chunk whitelist `IHDR`/`IDAT`/`IEND`; `iTXt`/`tEXt`/`eXIf` stripped; the `IDAT` stream byte-identical), shipped SHA-256 `563fad6919bae2e5403c63dc0476fa9844792f735e494b67a4fd6016ebf2c803`, pinned by `tests/test_super_diagram_design.py`. It has no machine colour gate: the formal governed-workspace colour audit remains open. Repo-wide README per-skill showcase sections were removed in the #548 storefront rewrite, so no per-skill section is added to the READMEs.

## Reproducible source check

```bash
git clone https://github.com/cathrynlavery/diagram-design /tmp/diagram-design-src
git -C /tmp/diagram-design-src checkout d7b0176d7e60c6f2ff54067991491ac7622c81fb
shasum -a 256 /tmp/diagram-design-src/skills/diagram-design/SKILL.md /tmp/diagram-design-src/LICENSE
```

Expected SHA-256 values: `0f8159717762225aad4f8aec9162ffecd1ad19f12f41157c5874dfc047017cc1` (upstream `SKILL.md`) and `bb7e12e91fecef43024111123ff784cec6c485585561d8b552557c0173b3ed29` (upstream `LICENSE`, byte-identical to [LICENSES/Diagram-Design-MIT.txt](../../../LICENSES/Diagram-Design-MIT.txt)).

On platforms without `shasum` (e.g. Windows), the standard-library equivalent:

```bash
git clone https://github.com/cathrynlavery/diagram-design /tmp/diagram-design-src
git -C /tmp/diagram-design-src checkout d7b0176d7e60c6f2ff54067991491ac7622c81fb
python -c "import hashlib; [print(hashlib.sha256(open(p,'rb').read()).hexdigest()) for p in ('/tmp/diagram-design-src/skills/diagram-design/SKILL.md','/tmp/diagram-design-src/LICENSE')]"
```
