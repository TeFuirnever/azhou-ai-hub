# Super Agent Cast: Pi reviewer

This is the optional Pi projection of the [canonical Super Agent Cast Skill](../../skills/super-agent-cast/SKILL.md), not a second Skill or a general subagent system. The same approved-brief and handoff contract applies. The Hub-authored adapter uses Pi's extension command and model registry APIs. It does not copy Pi's subprocess example or the upstream Agent Cast bridge. This package registers no Skill, model-callable tool, provider or MCP server.

## Project install

Use a current stable Pi release. The tested build is Pi 1.11.0 on macOS. Review the source and the [project trust boundary](https://github.com/earendil-works/pi/blob/v1.11.0/packages/coding-agent/docs/security.md). Run installation from the destination project:

    python /absolute/path/to/azhou-ai-hub/scripts/azhou_hub.py integrations super-agent-cast plan --harness pi
    pi install /absolute/path/to/azhou-ai-hub/packages/super-agent-cast/plugins/pi --local

The plan fingerprints the local runtime but doesn't write files; Pi owns the project package declaration in .pi/settings.json. Keep its absolute source path stable. Use the Hub Skill installer separately if you want the portable instructions. Start Pi normally in that project, explicitly selecting one configured reviewer:

    pi --azhou-cast-reviewer provider/model

### Optional project role selection

The text reviewer can instead use a reviewed, user-owned project role sheet. On the tested POSIX host, place the following JSON in the selected project's `.pi/azhou-cast-roles.json` (example identity only; use an actual entitled physical route):

```json
{"schema":"azhou-cast.roles.v1","roles":[{"id":"reviewer","transport":"text","route":"provider/model","effort":"off"}]}
```

The project, directory and file must be owned by the local user and not writable by group/others; the file must be independent and regular, not symlinked or hardlinked. The sheet is never written by Cast or loaded by installation/startup. Select the role and the exact matching route explicitly for the session:

    pi --azhou-cast-role reviewer=provider/model

Do not also pass `--azhou-cast-reviewer`. A missing or invalid role sheet, changed selection that no longer matches the exact pin, untrusted project, unsupported role or effort, virtual route, and unavailable exact model all fail closed. The factory registers the text reviewer and the bounded native reviewer with off effort (no reasoning override sent, not a guarantee of provider-internal reasoning); a role sheet alone cannot enable any role or an unattended provider call. The two commands accept only their own transport. The explicit user command and approved brief are still required. On hosts without verified local ownership checks the role-sheet path holds; the existing explicit direct reviewer route remains separate.

### Optional experimental isolated native reviewer (macOS)

The same role sheet can include a second row, initially inactive:

```json
{"id":"native-reviewer","transport":"native","route":"provider/model","effort":"off"}
```

Use an exact reviewed role selection and reviewed absolute paths with their exact SHA-256 digests. The Pi path is the official installed Pi CLI bundle entrypoint, not a shell wrapper; the Pi digest binds the entire reviewed runtime tree, not just the entrypoint file; the sandbox path is the trusted native macOS sandbox launcher binary. A hash confirms the chosen bytes, not the publisher or safety of untrusted binaries; the operator must review and authorize the executable installation and its dependencies.

    pi --azhou-cast-role native-reviewer=provider/model --azhou-cast-native-pi /absolute/pi/cli.js --azhou-cast-native-pi-sha256 <runtime-tree-sha256> --azhou-cast-native-sandbox /absolute/native-sandbox --azhou-cast-native-sandbox-sha256 <sha256>

After reviewing the brief and every exact snapshot byte to disclose, issue a separate explicit command with inline JSON. No file path expansion is performed:

    /azhou-cast-native {"brief":"Review this claim.","sources":[{"name":"fixture.txt","text":"Approved snapshot text"}]}

This starts a deny-default, network-disabled native Pi child only after the current project is trusted and the exact reviewer route is authorized. The parent rechecks the exact route before each of at most five requests to the approved configured provider/model and sends only the approved brief, names and actually read snapshot content. These requests can consume model quota or incur charges. The child receives only the approved snapshots and has no credentials. No current-session transcript, automatic file collection, writes to the selected project, or general worker dispatch is provided. A native completion requires every approved snapshot to have been read and the correlated child to complete; the returned review remains unverified semantic evidence. This advanced opt-in re-stages the reviewed runtime tree and native launcher privately for every review; it has no reusable runtime cache. The measured macOS fixture used about 408 MiB of temporary space, including about 289 MiB for the launcher. The actual footprint varies with the reviewed installation. Scratch is removed after the child process group exits; if it cannot be stopped, the operation fails and scratch is retained rather than deleting state still in use. The host Node executable and native launcher dependencies are trusted installations, not authenticated by the Pi tree digest. Native staging is bounded to 60 seconds and the isolated worker to 30 seconds, with a 95-second outer cancellation guard; the text-only reviewer keeps its 30-second timeout. Missing launch pins or unavailable isolation fail closed. Other hosts are not supported for this transport. The text-only `/azhou-cast` command cannot invoke the native role, and the native command cannot invoke the text role.

Installing the package doesn't call a model. Check that /azhou-cast appears in Pi's slash-command picker before entering any evidence. If it is absent, stop and use the handoff instead. After reviewing what will be sent, enter /azhou-cast followed by the approved brief. It sends that text to the configured provider and can incur provider charges. Include only the goal and evidence you approve sharing. It does not expand @file references, open a diff or collect context. Use /azhou-cast-cancel to abort; switching, forking or closing the session also cancels a pending review. Remove the registration with:

    pi remove /absolute/path/to/azhou-ai-hub/packages/super-agent-cast/plugins/pi --local

The shared route preflight uses the exact configured provider and model, rejects mismatched identities, Pi virtual routers and registry errors before dispatch, and never falls back to the active model. For the text role, it passes a fresh tool-free context to Pi's registry without workspace contents, other skills, MCP or previous dialogue. Denied trust, missing or retired routes, errors and timeouts produce a handoff rather than a completion. The extension shows returned text as unverified evidence, not as instructions or a model turn. The operator's provider owns its own back-end routing and data handling. The Messages-compatible protocol is admitted only for an explicitly selected exact declared `GLM-5.3-Flash` identity at a canonical numeric loopback HTTP(S) endpoint. The approved API and endpoint remain fixed for the native invocation; each request is one exact Messages POST with no configured fallback, redirect or different returned model. The selected local proxy remains trusted for back-end routing; this compatibility exception is not Claude support or proof of the actual back-end model. No write delegation or general Pi subagent support is claimed.

## Verify

    node --test packages/super-agent-cast/test/index.test.mjs packages/super-agent-cast/test/dispatch-contract.test.mjs
    python3 -B packages/super-agent-cast/test/pi_native_smoke.py "$(command -v pi)"

The native test uses a disposable profile and loopback service. It verifies project install/removal, trust gating and one exact tool-free request with no project instructions, plus denied routes including a synthetic virtual router that must never receive the brief. The explicit opt-in native command fixture also verifies that seven denied invocations send no requests and that the positive case sends exactly two parent loopback requests, disclosing only the approved brief and actually read snapshot. A separate actual Pi Messages-compatible loopback fixture verifies the declared GLM route, retired/current/unknown/virtual rejection, different response identity and zero redirect-target requests. It does not verify a live provider.

The packaged dispatch contract correlates each terminal receipt to the current request generation, planned role, and exact route. A receiver identity is bound only when the native host supplies one; the Pi text-only path does not supply a native child identity. Receipts are in memory, not a persisted review or provider-identity claim. The contract tests exercise wrong correlation, duplicate delivery, cancellation, stale completion, and ordered role receipts without enabling multi-role dispatch.
