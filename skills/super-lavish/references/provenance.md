# Provenance and local boundary

Repository-wide notice and the retained license copy live in [THIRD_PARTY_NOTICES.md](../../../THIRD_PARTY_NOTICES.md) and [Lavish-AXI-MIT.txt](../../../LICENSES/Lavish-AXI-MIT.txt).

## Imported source

| Field | Locked value |
|---|---|
| Audited source | configured user skill root, `lavish/SKILL.md` |
| Upstream | `https://github.com/kunchenguid/lavish-axi` |
| Immutable commit | `952b80866d6076773667e1b2ff2abe22eb79fd97` |
| Upstream tag | `lavish-axi-v0.1.100` |
| Upstream path | `skills/lavish/SKILL.md` |
| Upstream source SHA-256 | `00ea380ff3e993d58029e4467901333138726f734755e0eef254de2fe4c2f1ef` |
| CLI baseline | `lavish-axi@0.1.100` |
| npm integrity | `sha512-fAYIEMFYVgLF8/MSarJ/hl6pkwmHi0AKNXc2xmi2CxdMGAQpcRLb81rBg1rnGzxY+7mx3i/p69cedFlzeK95Hg==` |
| npm tarball SHA-256 | `6334dd84dde5cb83bb4bf07908af0b6e76fd46b9e0d59e8f40c94059d2cef923` |
| License | MIT, copyright 2026 Kun Chen |

Git and npm carry identical generated Skill and MIT license bytes, unchanged from the previous pin. The candidate tarball matches the official registry's npm integrity. Lavish 0.1.99 limits default server discovery to configured/loopback addresses, and 0.1.100 adds explicit public-origin configuration. Neither change grants authority to publish or expose a session. A synthetic, loopback-only macOS CLI check opened a session, loaded its URL over HTTP, and ended it without browser launch or publication. This does not verify human browser review or a native agent invocation.

## Azhou-maintained adaptation

Azhou AI Hub keeps the upstream CLI-first design: the current workflow, design direction, playbooks, polling rules, editable-whiteboard behavior, export/share commands, and session-end semantics are read from the locked CLI at run time. The local layer:

- narrows frontmatter to the neutral `name`, `description`, and `invocation` contract;
- pins npm execution to `0.1.100` for reproducibility where upstream instructs the unpinned `npx -y lavish-axi`;
- adds the Azhou identity, stage language, status dictionary, and stable receipt ([brand-layer](brand-layer.md));
- adds setup, provenance, capability mapping, and explicit authorization checkpoints (publication, global installs, hook installs, session reopening);
- adds the write gate that the artifact workflow in `SKILL.md` and [setup](setup.md) carry: the artifact's path is checked before anything is written;
- keeps the pre-rename `/lavish` name working as a compatibility trigger;
- names the functional boundaries with `super-archify`, `super-excalidraw-diagram`, and `super-imagegen` in the description.

No Lavish application code, browser bundle, logos, screenshots, or runtime assets are vendored. `npx` downloads the external CLI at execution time; `skills/super-lavish/` contains the Azhou-authored orchestration layer only. The CLI's own bundled third-party components are attributed by the upstream `THIRD-PARTY-NOTICES.md` shipped inside the npm package (SHA-256 `882673c8dec1bd8ad6ab936a08e83eb0ed86cba7c79780ab9cfb055dae67aeef` at this release); they are consumed at run time through `npx`, not redistributed from this repository.

## Showcase scene

`assets/skills/super-lavish-effect.png` (added 2026-11-16) is the package's skill showcase scene under skill-standard §4. It was generated with the maintainer's local azhou-gen pipeline: azhou-scenes `article_16_9` mode, Qwen-Image-2.1 edit with the hash-locked canonical fox reference (SHA-256 `bb86cf0a9e80beee8647aeaae19506eb410d2fc19b4ba93c1ec0e2c4d1e0f8a2`), scene quality anchor `04-code-review-rework` recorded observation-only (`used_as_image_gen_reference=false`), final tier, seed 23, and the 1664×960 raw candidate shipped unmodified (candidate SHA-256 `d41c71a2eec7976c0cd8dd4c0e2c1fef7b19642b1528d4c924d9e06c4e491a97`). The full receipt chain (run `azhou-20261116T032044Z-lavish-circle-s2`, preflight → dispatch → postflight, `execution_scope=local_candidate_only`, `asset_status=HOLD` until the named human visual P0 approved it on 2026-11-16) and the approval record stay Git-external in the maintainer's store. Repository-wide notice: [THIRD_PARTY_NOTICES.md](../../../THIRD_PARTY_NOTICES.md).

## Reproducible source check

```bash
curl -fsSL https://raw.githubusercontent.com/kunchenguid/lavish-axi/952b80866d6076773667e1b2ff2abe22eb79fd97/skills/lavish/SKILL.md \
  | shasum -a 256
```

Expected SHA-256: `00ea380ff3e993d58029e4467901333138726f734755e0eef254de2fe4c2f1ef`.

On platforms without `shasum` (e.g. Windows), the standard-library equivalent:

```bash
curl -fsSL https://raw.githubusercontent.com/kunchenguid/lavish-axi/952b80866d6076773667e1b2ff2abe22eb79fd97/skills/lavish/SKILL.md \
  | python -c "import sys,hashlib; print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest())"
```

Release tarball check:

```bash
curl -fsSL -o /tmp/lavish-axi-0.1.100.tgz https://registry.npmjs.org/lavish-axi/-/lavish-axi-0.1.100.tgz
shasum -a 256 /tmp/lavish-axi-0.1.100.tgz
npm view lavish-axi@0.1.100 dist.integrity
```

Expected tarball SHA-256: `6334dd84dde5cb83bb4bf07908af0b6e76fd46b9e0d59e8f40c94059d2cef923`. Expected npm `dist.integrity`: `sha512-fAYIEMFYVgLF8/MSarJ/hl6pkwmHi0AKNXc2xmi2CxdMGAQpcRLb81rBg1rnGzxY+7mx3i/p69cedFlzeK95Hg==`.

## Fidelity classification

Classification: `faithful` — the upstream review workflow and its CLI-first design are preserved at the locked baseline; the local layer only repackages (neutral frontmatter, locked version pin, Azhou interaction layer, authorization checkpoints) and adds or removes no capability route. The canonical name is `super-lavish` (renamed from `lavish` under the repository rename milestone); the old name survives only as a compatibility trigger in the entry description. Skill-standard §2.3.
