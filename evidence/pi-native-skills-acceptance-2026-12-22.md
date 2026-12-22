# Pi native Hub Skills acceptance · 2026-12-22

Base: `da1b45467b52a1a7683b3687c2957cd41cf10c3a`. macOS 27.3 (arm64), Pi 1.11.0, Node 24.24.0, Python 3.15.2. A fresh project and a transient Pi profile were used. No daily profile, project, credentials, remote model, network account, or publication was used.

| Evidence | Result |
| --- | --- |
| Managed copy installation | 25 packages, one dry run and plan-bound apply per Skill. All receipts were present; 1,521 file paths, content digests and executable modes matched source. |
| Native discovery | Pi RPC returned exactly the 25 installed project paths with explicit project approval. Explicit denial returned zero project Skills. |
| Native explicit invocation | Native Pi `/skill:<name>` expanded the exact installed entry body, package path, and trailing user argument in all 25 requests to an anonymous loopback mock. A denied project did not expand the control. Tools, context-file loading, extensions and MCP were off. |
| Installed helper controls | ASD-STE100 rejected a fixture with the two expected rule IDs; Maker’s Mark rendered declared Pi provenance and refused an unreviewed edit without writing output. |
| Deterministic package checks | All 22 repository benchmark groups covering the 25 Skills passed; the four Foundation adapters share one group. These checks run outside Pi, not via model-selected tool calls. |

Examples past installation and loading: Arch Doc scaffold and validation; Archify accepts its rendered example and rejects broken HTML; Brainstorming's local server returns 403 before authentication and serves the fixture after; Diagram Design rejects remote asset references in offline checks; ASD-STE100 reports the intended lint violations; Maker's Mark tests preserving, replacing, and rejecting marks at their stated boundaries. Some other groups certify only wiring or artifact-verifier logic. No mock response is credited as task completion.

## Reproduce

Run in a clean checkout using the repository virtualenv and Pi 1.11.0:

```sh
python -B benchmarks/foundation-cli/pi_native_skills.py --pi "$(command -v pi)"
python -B scripts/verify.py --benchmarks-only
```

The probe uses a local throwaway workspace, anonymous loopback endpoint, no ambient provider credentials or project trust files, and no saved session. No test installs Pi or changes its real configuration.

## Remaining real-provider evidence

- A real model can follow all 25 Skills, select them when asked naturally, resolve each package's references, and use the required tools correctly: not tested. Run freshly isolated tasks with the existing per-Skill rubrics and inspect the actual artifacts and actions, not the final response alone.
- Imagegen's owned private runtime, Lavish's browser/feedback actions, GH AXI integration against an authorized repository, and Agent Cast's real participants require separate authorized integration checks. Offline fixtures validate their stated holds, handoff, credential/runtime, or output rules where executable; they do not establish service availability, successful delegation, rendering, publication, or safety of third-party actions.
- This is evidence for Pi's ordinary project Skill surface only. It does not validate native Pi support for a desktop plugin, Workbench provider telemetry, or the Engineering Kit.
