# Doctor Treehouse snapshot — Codex CLI — 2026-11-29

This receipt records a headless Codex CLI experience check and a project-scope installation update. Temporary paths, lease identities and raw host transcripts remain in local ignored evidence.

## Tested candidate

- Base Git commit: `08af90041f1f8181f4635427b451515e6adb7d09`, with the Doctor repair and documentation changes in the working tree.
- `scripts/azhou_hub.py` SHA-256: `9526eb2336a323ffcf288083986a4c66ffc4608e3bb9a8375623e321ad3cdf1b`.
- Canonical `super-azhou-doctor` package digest: `1297e5c8dbe030ac26d2b79f16a64c2b29cfafd684ea49d41372dbc876465c95` using the Foundation package digest algorithm.
- Host: macOS, Codex CLI `0.171.0-alpha.13.2`, Python 3.15.2 and Treehouse 3.1.8. The runs used the existing signed-in host in headless read-only mode.

## Observations

1. In a disposable Git repository and isolated Treehouse pool, Codex loaded the project-scoped candidate Skill through an explicit invocation. It displayed the startup event, ran the Foundation doctor with the requested pool boundary, and reported a healthy recorded lease and its snapshot limitations. An unrelated missing-path entry remained in the pool state; state bytes, modification time and change time remained unchanged. The temporary lease was returned by its ID and holder.
2. The maintainer's existing project-scoped Doctor copy was updated from the tested package and its package digest matched the canonical source. The Doctor entry in the project-scoped Ask Azhou router was updated separately; an unrelated existing router difference was preserved. Codex discovery reported the Doctor copy enabled.
3. A second explicit Codex invocation used the installed project copy and an unrelated directory as the Treehouse boundary. It reported the installed copy as matching and the boundary check as failed, explained the next step, and did not present the failure as a healthy lease. This run ignored user configuration and used read-only mode. The tracked checkout status was unchanged across the run.

## Limits

These checks cover two headless Codex CLI scenarios, not the interactive desktop or other agent hosts. A recorded lease is not a live writer lock. The older Foundation host receipts do not cover this implementation. The first host run logged unrelated configuration, global Skill scan and marketplace-refresh warnings; they are not evidence of Doctor failure or overall host health. No shared host configuration or global Skill installation was changed for this check.
