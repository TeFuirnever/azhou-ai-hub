# Windows staged Skill publication denial

Experience review: The managed copy setup CLI reported the failed publication and actionable next steps for injected WinError 5, 32 and 33. The sandboxed fixtures exercised one publication attempt, a successful explicit rerun after rollback, permanent denial with no installed copy or receipt, and preservation of an independently created destination.

The change adds diagnosis without changing publication, permissions, planning, receipt writes or rollback. Windows may report a transient sharing conflict or persistent access denial. The historical Windows 10 report in [#798](https://github.com/TeFuirnever/azhou-ai-hub/issues/798) did not identify the handle owner; the injected errors do not resolve that uncertainty. The native Windows test intentionally holds a stage-directory handle to validate the controlled denial separately from the reported field incident.
