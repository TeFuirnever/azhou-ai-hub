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
