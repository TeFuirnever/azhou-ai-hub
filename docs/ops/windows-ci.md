# Windows verification in CI

Both Windows jobs run `python scripts/verify.py`; only the unittest modules are
split. If either shard fails or its report is missing, **Required** stays red.
Linux prepares the hash-locked wheel once; each Windows job checks the lock
again when installing offline.

After a transient failure, use **Re-run all jobs**, not **Re-run failed jobs**.
Only reports for the current revision, workflow run, and attempt can count.
Find the successful aggregate under the existing `windows-unit-tests` artifact
name. Rerunning a successful run replaces that artifact, so its old link expires.

If sharding itself blocks delivery, open a normal revert PR for the Windows
sharding rollout. Verify that the original serial Windows job runs the full
deterministic gate and publishes the report before merging the revert. Never
treat a failed shard as a pass or switch verification modes within a run.
