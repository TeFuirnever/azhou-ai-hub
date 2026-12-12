# Collaboration scenes

## Independent plan

Give both agents the same objective, constraints, approved evidence, and acceptance test. Keep the primary plan out of the second agent's brief. Ask for an approach, tradeoffs, and falsifiable assumptions. Verify disputed assumptions before synthesizing; keep material disagreements visible.

## Plan critique

Send the approved plan, success criteria, hard constraints, and excluded approaches. Ask which premises are unsupported, what could fail, and what simpler option is viable. Separate a verified issue from a hypothesis. Critique does not authorize edits.

## Bounded implementation

Dispatch only an explicitly authorized task with a separate host-enforced writable workspace. Include allowed paths, protected paths, acceptance tests, and the expected patch and test evidence. The delegate returns changes for review without committing, merging, deploying, or modifying the active checkout. Check the patch scope and rerun the acceptance tests before adopting it.

## Diff review

Send the approved diff and only the context needed to evaluate its intent. Request severity, exact affected location, user impact, and a reproducible check for each finding. Verify against the current code. Do not turn review into an edit without authorization.

## Second opinion

Ask one concrete question. Provide only enough approved context to answer it and ask the reviewer to label confirmed facts, inference, and uncertainty. Do not turn advice into action.
