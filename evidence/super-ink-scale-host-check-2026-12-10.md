# Super Ink Scale: bounded native Kimi Code check

- Runtime: Kimi Code 2.9.0 using its native CLI Skill tool, in an isolated temporary directory with only the candidate package supplied through `--skills-dir`.
- Package: wiring package digest `fa9aac1677d6a3b8714df26b5fd51a3a47e6699d5eedc1b8e1b725e36467600a`.
- Scenario: a synthetic audit-only request reports two replicates for C, three for A and B, highest scores for A, and no artifacts. No actual repository under evaluation or private traces were provided.
- Observed: the transcript shows `Skill(super-ink-scale)` and successful reads of the blinded protocol and brand reference. The final answer held pruning, distinguished missing access evidence from a negative result, and requested complete fresh replicates, available artifacts and a treatment audit. No shell calls, edits or experimental jobs were observed.
- Limits: this is one native invocation smoke on a synthetic task, not a three-arm outcome or repeatability result. Claude Code invocation was not verified because that CLI reported it was not logged in. Codex, ZCode and other host invocation were not tested here.
