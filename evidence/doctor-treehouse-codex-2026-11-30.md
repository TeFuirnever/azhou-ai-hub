# Doctor Treehouse snapshot after main synchronization — Codex CLI — 2026-11-30

This receipt records a headless Codex CLI experience check of the Doctor repair after it was applied to main. Temporary paths, lease identities and raw host transcripts remain in local ignored evidence.

## Tested candidate

- Candidate commit: `6e8f290b65528c2c2c3c2bbba830298508ea4899`, based on main commit `dafd8074bb26db93591b4e566f26501decc36313`.
- `scripts/azhou_hub.py` SHA-256: `850a3377f6fc4cbc47a3dca6a31d00d847daf71211a1f5cd8483253d29cf6b12`.
- `super-azhou-doctor/SKILL.md` SHA-256: `1ab083d4c48d6d9356507629dcc6d88bba00230434bc04c59f2f61ef4f13de72`.
- Host: macOS, Codex CLI `0.171.0-alpha.13.2`, Python 3.15.2 and Treehouse 3.1.8. The host ran headlessly in read-only mode with user configuration ignored.

## Observation and limits

In a disposable Git repository and isolated Treehouse pool, an explicit Skill invocation ran the candidate Doctor against the requested boundary. Doctor reported a healthy recorded lease and explained that the snapshot does not prove a live writer lock. An unrelated missing-path entry remained in the pool state; state bytes, modification time and change time were unchanged. The temporary lease was returned by its ID and holder. Source and checkout HEAD remained unchanged during the run.

This check covers one headless Codex CLI scenario, not the interactive desktop or other hosts. The previous [2026-11-29 receipt](doctor-treehouse-codex-2026-11-29.md) records the invalid-boundary experience and installed project copy against the earlier candidate; those observations are not a second replay on this candidate.

## Seed-inventory follow-up

The next candidate, `b864ddfc934557f2177e3d8d32a6d42a291627c9`, also rejects an invalid Treehouse seed-inventory digest. Its `scripts/azhou_hub.py` SHA-256 is `9725598cb2c9b13a7e0ba75054fdbaa4388dc1837baa0938588f64095545852e`, and its `super-azhou-doctor/SKILL.md` SHA-256 is `ebb40e7a853b5b9c19cb9c933f4648774a29dda3117ec8fb185277674a062028`.

A second headless Codex invocation used the same host and read-only configuration, an isolated pool, a seeded file and a path with non-ASCII and HTML-sensitive characters. Doctor returned healthy, explained that the digest does not authenticate the lease identity, and left state and key bytes and modification times unchanged. A separate isolated Treehouse 3.1.8 check established that a modified seed digest fails Doctor and causes Treehouse to classify the entry as recovered. Both temporary leases were returned by ID and holder. The installed project-scoped Doctor copy was synchronized to this candidate; other hosts and the desktop remain unverified.

The same seeded-pool host scenario was replayed after malformed recovery-metadata handling was tightened in candidate `f0170b2cef52f6f9a8d46dfacd370d7913536651`. The script SHA-256 was `22aafc3640292987deb64fa111255e0f53a86c99cd492b316519aee0a1c00b67`; the Skill bytes were unchanged from the preceding run. The diagnostic passed with the same snapshot limitations, state and key stayed unchanged, and the temporary lease was returned by ID and holder.

After synchronization with main commit `59b639889428e9d374f8fa4e65728c239bf0e862`, candidate `c6ea0c4da05f94df3221a84e20877521f65702d8` replayed the same seeded-pool scenario. The script SHA-256 was `d9162be55e7b66dc62c567d3c4c205302fd5d071366f363cc63dbb619efeba3b`; the Skill bytes were unchanged. The diagnostic again passed with the same snapshot limits, state and key stayed unchanged, and the temporary lease was returned by ID and holder.
