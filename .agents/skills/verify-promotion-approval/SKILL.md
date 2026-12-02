---
name: verify-promotion-approval
description: Exhaustively check Super Repo Pedant's exact approval binding over a bounded set of real Git and CLI inputs. Use when the promotion gate, evaluated diff, binding digest, or post-application verification changes.
metadata:
  internal: true
---

# Verify promotion approval

## Property

With a valid candidate, a clean checkout in the correct phase, and the other promotion requirements satisfied, `gate` and `verify-applied` succeed only when the external approval anchor, evaluation binding, and human approval binding all match the actual source binding and the evaluated diff matches the actual patch bytes. Each command may report success only for its own phase.

If this breaks, approval for another patch can be treated as approval for the one being checked.

## Run

From the repository root, run this command with Python 3.11 or newer and Git on `PATH`.

```sh
python3 -B .agents/skills/verify-promotion-approval/scripts/check-approval.py
```

The checker enumerates every combination in the table below and calls the real Python CLI on a temporary Git repository. The oracle decides which combinations are allowed from the approval contract. Python's standard library suffices because the domain has a finite set of input classes. Git executes the real checkout and patch operations. The report records the actual Python and Git versions. The initial check used Python 3.15.2 and Apple Git 2.54.0.

| Input | Values covered |
| --- | --- |
| Phase | `gate` at the approved base, `verify-applied` at a separate commit with the approved parent and tree |
| External approval anchor | Current, stale, omitted |
| Evaluation source binding | Current, stale, omitted |
| Human approval source binding | Current, stale, omitted |
| Evaluated and approved diff digest | Actual patch, byte-different patch that produces the same Git tree |

That gives 108 cases. Two should succeed and 106 should be rejected. The temporary project has one changed regular file. Stale bindings come from changing the bytes of the same patch and obtaining a distinct binding with `bind`. Both diff fields change together so the record still describes an internally consistent approval.

## Read the result

Exit 0 means all 108 observed outcomes matched expectations. In a mismatch, read `counterexamples` in the JSON report. It identifies the phase, each supplied field's class, the expected decision, the observed exit and success flags, and the reported errors. Retain that JSON outside the checkout.

- If a valid phase succeeds with one stale binding, that source of approval failed to constrain the decision. Report the exact field and witness without promoting or modifying the product.
- If a valid case fails, inspect the CLI's error and the fixture preconditions. Treat a rejected fixture or obsolete schema as a checker issue only after confirming the current contract.
- An all-current case returning the other phase's success flag is also a finding.

## Prove the checker detects breaks

```sh
python3 -B .agents/skills/verify-promotion-approval/scripts/check-approval.py --prove-break
python3 -B .agents/skills/verify-promotion-approval/scripts/check-approval.py
```

`--prove-break` disables one of the four guards at a time in a temporary copy of the real CLI. Each variant must accept the case whose only mismatch belongs to that guard. A fifth variant makes `gate` falsely report that application was verified. The report records the witness for each variant. The check fails if it misses a break or cannot find the line to change. Temporary copies are removed automatically.

## Coverage and maintenance

Last confirmed product commit: `49957ce42b926385652ea0ebefc3036335590038`

| Coverage | Source |
| --- | --- |
| Exact approval requirement and phase meanings | [Evolution contract](../../../skills/super-repo-pedant/references/evolution-contract.md#evaluation-and-promotion) |
| CLI decisions and output flags | [manage_evolution.py](../../../skills/super-repo-pedant/scripts/manage_evolution.py), `cmd_gate` and `parse_args` |
| Exact patch digest and source binding against real Git | [promotion_binding.py](../../../skills/super-repo-pedant/scripts/promotion_binding.py), `describe` |
| Valid synthetic candidate and evaluation shape | [test_manage_evolution.py](../../../tests/test_manage_evolution.py), `candidate_fixture` and `evaluation` |

If the covered files or fixture semantics changed after the sync commit, trace the current CLI against the property and rerun the normal and broken checks. Update the sync commit only after confirming the property still describes the product and recording the outcome. Use `$pstack-azhouzhou:maintain-formal-verification-skill` when bringing the checker back in sync with intended changes.

The result is exhaustive within the table. Other inputs include arbitrary JSON and Git histories, dirty checkouts, concurrent writers, and multiple-file patches. Reviewer identity and authority, the actual apply operation, and the quality of evaluation evidence require their own checks.
