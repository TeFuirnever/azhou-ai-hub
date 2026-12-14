# DSH Web turn preview

Developer-only, not an installed Workbench or a Desktop support claim. The tested host is
`@deepseek-ai/dsh@0.2.2-rc.5` with its matching session projection and client modules,
the pinned peers in [package.json](package.json), Pi AI 1.10.0 and Node 24 on macOS.
Do not enable this on an existing profile or point the fixture at a live model.

Use an empty disposable directory with that trusted runtime already available. Preserve
`examples/dsh/` beside `examples/turn-evidence.mjs`; expose the existing dependencies via
the fixture's `node_modules`. Run `node --test examples/dsh/check.mjs` there. It imports
the actual meter and does not install or download anything. To try the native slot:

1. Link `node_modules/@local/azhou-workbench-preview` to the staged `examples/dsh`.
2. In the fixture's Web composition patch, add an `insert` entry with id
   `azhou-workbench-preview` and name `@local/azhou-workbench-preview`. Use a synthetic
   loopback provider only. Launch the isolated host with `dsh --profile web --patch
   <fixture-patch> --no-open --host 127.0.0.1 --port 0`, with HOME, DSH_HOME and
   DSH_AGENTS_HOME inside the fixture. Remove the fixture after the host exits.
3. Complete turns reporting 7 and 11 output tokens in different sessions, switch
   A → B → A, then omit completion usage. Expect 7 → 11 → 7 in the composer and
   only elapsed time for the incomplete sample.

The host registers one session projection. Its checkpoint has bounded, numeric
attempt facts and lifecycle markers, not message content. Only the last completed
turn's elapsed milliseconds and optional output count go to the session-scoped
dock. New turns clear the reading; failed turns do not leave a stale one.
The [shared clock](../turn-evidence.mjs) owns elapsed time. DSH's
`deriveTurnTokenUsage` owns retry aggregation. Above 512 lifecycle rows or with
any ambiguous sample, omit output rather than report a partial count. The
Pi AI route collapses absent completion counts and reported zeros to the same
value, so this preview cannot attest a zero. No generation rate is inferred.
