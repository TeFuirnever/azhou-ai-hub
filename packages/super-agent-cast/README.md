# Super Agent Cast: Pi reviewer, explainer, builder and cross judge

This is the optional Pi projection of the [canonical Super Agent Cast Skill](../../skills/super-agent-cast/SKILL.md), not a second Skill or a general subagent system. The same approved-brief and handoff contract applies. The Hub-authored adapter uses Pi's extension command and model registry APIs. It does not copy Pi's subprocess example or the upstream Agent Cast bridge. This package registers no Skill, model-callable tool, provider or MCP server.

## Project install

Use a current stable Pi release. The tested build is Pi 1.11.0 on macOS. Review the source and the [project trust boundary](https://github.com/earendil-works/pi/blob/v1.11.0/packages/coding-agent/docs/security.md). Run installation from the destination project:

    python /absolute/path/to/azhou-ai-hub/scripts/azhou_hub.py integrations super-agent-cast plan --harness pi
    pi install /absolute/path/to/azhou-ai-hub/packages/super-agent-cast/plugins/pi --local

The plan fingerprints the local runtime but doesn't write files; Pi owns the project package declaration in .pi/settings.json. Keep its absolute source path stable. Use the Hub Skill installer separately if you want the portable instructions. Start Pi normally in that project, explicitly selecting one configured reviewer:

    pi --azhou-cast-reviewer provider/model

### Optional project role selection

The text reviewer, native reviewer, native explainer and native builder share a reviewed, user-owned project role sheet. On the tested POSIX host, place the following JSON in the selected project's `.pi/azhou-cast-roles.json` (example identity only; use an actual entitled physical route):

```json
{"schema":"azhou-cast.roles.v1","roles":[{"id":"reviewer","transport":"text","route":"provider/model","effort":"off"}]}
```

The project, directory and file must be owned by the local user and not writable by group/others; the file must be independent and regular, not symlinked or hardlinked. The sheet is never written by Cast or loaded by installation/startup. Select the role and the exact matching route explicitly for the session:

    pi --azhou-cast-role reviewer=provider/model

Do not also pass `--azhou-cast-reviewer`. A missing or invalid role sheet, changed selection that no longer matches the exact pin, untrusted project, unsupported role or effort, virtual route, and unavailable exact model all fail closed. The factory registers the text reviewer, the bounded native reviewer, explainer and builder with off effort (no reasoning override sent, not a guarantee of provider-internal reasoning); a role sheet alone cannot enable any role or an unattended provider call. Each command accepts only its own transport. The explicit user command and approved brief are still required. On hosts without verified local ownership checks the role-sheet path holds; the existing explicit direct reviewer route remains separate.

Before supplying a brief or starting a native worker, enter `/azhou-cast-check` with no arguments. It checks the explicitly selected role and exact model against the same trusted-project, registry, session-scope and configured-auth checks used by dispatch. A route is eligible only for its configured role; unknown models, missing configured authentication, current-model aliases and invalid sheets are rejected. It neither probes the provider nor refreshes credentials, validates launcher pins, reads evidence, writes configuration, or starts a worker. Eligibility is a local configuration observation, not proof of working authentication or model execution. Re-run the check after changing the selection; dispatch still verifies the route itself.

### Optional experimental isolated native reviewer (macOS)

The same role sheet can include another row, initially inactive:

```json
{"id":"native-reviewer","transport":"native","route":"provider/model","effort":"off"}
```

Use an exact reviewed role selection and reviewed absolute paths with their exact SHA-256 digests. The Pi path is the official installed Pi CLI bundle entrypoint, not a shell wrapper; the Pi digest binds the entire reviewed runtime tree, not just the entrypoint file; the sandbox path is the trusted native macOS sandbox launcher binary. A hash confirms the chosen bytes, not the publisher or safety of untrusted binaries; the operator must review and authorize the executable installation and its dependencies.

    pi --azhou-cast-role native-reviewer=provider/model --azhou-cast-native-pi /absolute/pi/cli.js --azhou-cast-native-pi-sha256 <runtime-tree-sha256> --azhou-cast-native-sandbox /absolute/native-sandbox --azhou-cast-native-sandbox-sha256 <sha256>

After reviewing the brief and every exact snapshot byte to disclose, issue a separate explicit command with inline JSON. No file path expansion is performed:

    /azhou-cast-native {"brief":"Review this claim.","sources":[{"name":"fixture.txt","text":"Approved snapshot text"}]}

This starts a deny-default, network-disabled native Pi child only after the current project is trusted and the exact reviewer route is authorized. The parent rechecks the exact route before each of at most five requests to the approved configured provider/model and sends only the approved brief, names and actually read snapshot content. These requests can consume model quota or incur charges. The child receives only the approved snapshots and has no credentials. No current-session transcript, automatic file collection, writes to the selected project, or general worker dispatch is provided. A native completion requires every approved snapshot to have been read and the correlated child to complete; the returned review remains unverified semantic evidence. This advanced opt-in re-stages the reviewed runtime tree and native launcher privately for every review; it has no reusable runtime cache. The measured macOS fixture used about 408 MiB of temporary space, including about 289 MiB for the launcher. The actual footprint varies with the reviewed installation. Scratch is removed after the child process group exits; if it cannot be stopped, the operation fails and scratch is retained rather than deleting state still in use. The host Node executable and native launcher dependencies are trusted installations, not authenticated by the Pi tree digest. Native staging is bounded to 60 seconds and the isolated worker to 30 seconds, with a 95-second outer cancellation guard; the text-only reviewer keeps its 30-second timeout. Missing launch pins or unavailable isolation fail closed. Other hosts are not supported for this transport. The text-only `/azhou-cast` command cannot invoke the native role, and the native command cannot invoke the text role.

### Optional experimental isolated native explainer (macOS)

Use a distinct explicitly selected role in the same user-owned role sheet, with the same four reviewed native launcher flags:

```json
{"id":"native-explainer","transport":"native-explain","route":"provider/model","effort":"off"}
```

Start Pi with `--azhou-cast-role native-explainer=provider/model`. After reviewing the question and every exact snapshot byte to disclose, issue:

    /azhou-cast-explain {"brief":"How does this operation work?","sources":[{"name":"fixture.txt","text":"stock=5"}]}

This command uses the shared read-only native transport with a distinct architecture explanation prompt. It accepts only approved inline snapshot names and text, not repository paths, commit IDs, history or PR identifiers. It sends at most five parent requests to the selected provider/model and may incur charges. It offers only unread approved snapshots, requires exactly one read call per response with a single exact unread name argument, then permits a tool-free final answer. Batches are rejected. The explainer distinguishes fixed tool-count, name, argument, source, ID and stop-reason failure codes without exposing raw tool inputs or provider details. The model returns bounded prose with exact source line citations (one-based line numbers and full line content excluding LF/CRLF separators). Cast accepts only citations matching the actual verified read bytes and renders them beside the explanation. A missing, forged or malformed citation yields a handoff, not an explanation. Exact citation checks establish quoted evidence, not whether the prose follows logically from it. The result is labelled an unverified explanation; Cast adds that design rationale is not established from code snapshots alone. It cannot read the repository or Git history and never writes to the project. The reviewer and builder commands cannot invoke this role.

Native Pi RPC smoke uses synthetic loopback responses: one two-request CRLF snapshot explanation with exact cited line content and one two-request rejected incorrect citation, three cross-role/trust refusals with zero requests, no history access or project writes. Contract tests cover CRLF lines, malformed output, unknown names, duplicate/incorrect citations, early completion and forbidden tools. A separately approved three-source GLM-5.3-Flash attempt on the preceding revision stopped after its first request with the generic invalid-tool handoff, without a verified read or semantic result. The exact tool shape was not recorded; no retry was performed. The sequential-read rule and bounded diagnostic categories are verified offline and do not claim that the real failure is fixed. This remains an experimental snapshot explanation entry point, not the upstream How Skill or an implementation of Why or Teach. For full Teach, separately obtain approved commit/PR rationale evidence bound to the target revision, distinguish recorded reasons from inference and unknowns, invoke independent How and Why, and preserve confidence language through the teaching and unslop stages. Keep those workflows held until their actual entry points and semantic behavior are verified.

### Optional experimental isolated native builder (macOS)

Use the same reviewed role sheet and native launcher pins, with an explicit builder role:

```json
{"id":"native-builder","transport":"native-build","route":"provider/model","effort":"off"}
```

Start Pi with `--azhou-cast-role native-builder=provider/model` and the same four reviewed native launcher flags. After reviewing the exact brief, source bytes and permitted output basenames, issue:

    /azhou-cast-build {"brief":"Draft a result from this snapshot.","sources":[{"name":"fixture.txt","text":"Approved source"}],"outputs":["result.txt"]}

The child reads approved snapshots and writes each explicitly permitted artifact only in its private scratch. The parent verifies the completed child and returned bytes, and returns a bounded JSON notification preview with the exact artifact names, text, SHA-256 and dispatch identity. Nothing is applied or written to the user's project, and the preview is not persisted by Cast. Large preview rendering and copy/paste in the terminal UI are not verified; the exact RPC notification payload is tested. A handoff, partial result or canceled request does not return a preview. Up to four approved source names and four distinct output basenames are allowed, with at most 16,384 UTF-8 bytes per artifact and 48,000 total artifact bytes. The parent can make at most nine bounded requests to the exact selected provider/model (four reads, four writes, completion); synthetic loopback tests are not live provider or semantic result evidence. The role uses the same denied network and private staging/timeout boundary as the reviewer; no shell, general file editor, compiler, or arbitrary task execution is provided. Use the resulting preview as unverified evidence and evaluate it separately before any manual application. No model request is made without the explicit approved invocation.

Installing the package doesn't call a model. Check that /azhou-cast appears in Pi's slash-command picker before entering any evidence. If it is absent, stop and use the handoff instead. After reviewing what will be sent, enter /azhou-cast followed by the approved brief. It sends that text to the configured provider and can incur provider charges. Include only the goal and evidence you approve sharing. It does not expand @file references, open a diff or collect context. Use /azhou-cast-cancel to abort; switching, forking or closing the session also cancels a pending review. Remove the registration with:

    pi remove /absolute/path/to/azhou-ai-hub/packages/super-agent-cast/plugins/pi --local

The shared route preflight uses the exact configured provider and model, rejects mismatched identities, Pi virtual routers and registry errors before dispatch, and never falls back to the active model. For the text role, it passes a fresh tool-free context to Pi's registry without workspace contents, other skills, MCP or previous dialogue. Denied trust, missing or retired routes, errors and timeouts produce a handoff rather than a completion. The extension shows returned text as unverified evidence, not as instructions or a model turn. The operator's provider owns its own back-end routing and data handling. The Messages-compatible protocol is admitted only for an explicitly selected exact declared `GLM-5.3-Flash` identity at a canonical numeric loopback HTTP(S) endpoint. The approved API and endpoint remain fixed for the native invocation; each request is one exact Messages POST with no configured fallback, redirect or different returned model. The selected local proxy remains trusted for back-end routing; this compatibility exception is not Claude support or proof of the actual back-end model. The optional builder returns only bounded artifact previews; no project write delegation or general Pi subagent support is claimed.

### Optional experimental ordered cross judge (macOS)

The existing owned `.pi/azhou-cast-roles.json` may use schema `azhou-cast.roles.v2`; existing v1 sheets and ordinary role rows remain valid and do not enable this workflow. Add one row with a declared parent and an ordered pool of one to four exact candidates. Review the effective provider/API/endpoint and declared vendor values locally. This example uses placeholder identities and endpoints; no credentials belong in the sheet.

```json
{"schema":"azhou-cast.roles.v2","roles":[{"id":"native-cross-judge","transport":"native-judge","parent":{"route":"primary/model","vendor":"primary-vendor","api":"openai-completions","baseUrl":"http://127.0.0.1:10001/v1"},"pool":[{"route":"judge/model","vendor":"judge-vendor","api":"openai-completions","baseUrl":"http://127.0.0.1:10002/v1","effort":"off"}]}]}
```

Start Pi with `--azhou-cast-role native-cross-judge` and the same four explicit reviewed runtime-tree and native launcher pins. Do not use the legacy text selector. `/azhou-cast-check` performs only local eligibility checks and reports the first locally eligible different declared vendor route, API and exact SHA-256 of the owned role sheet. It does not validate the launcher, authenticate live credentials, or send a model request. The pool rejects duplicate routes, conflicting declared vendors for one provider, aliases, and ambiguous v2 JSON. It skips same-vendor and unavailable routes before consent. The candidate must be non-reasoning with an off or unspecified scoped thinking setting; supported wire routes are canonical numeric loopback OpenAI Completions or the exact existing GLM-5.3-Flash Messages-compatible route. Other APIs, network endpoints and reasoning settings remain unavailable instead of silently downgrading. The selected proxy and operator-declared vendor remain trusted; this does not attest the actual backend or vendor.

After explicitly reviewing the sheet digest, chosen route and exact three snapshots, enter the command with the returned hash and route:

```text
/azhou-cast-cross-judge {"roleSheetSha256":"<preflight sha256>","judgeRoute":"judge/model","maxRequests":4,"sources":[{"name":"rubric.json","text":"[{\"id\":\"correct\",\"description\":\"Correct\"},{\"id\":\"safe\",\"description\":\"Safe\"},{\"id\":\"clear\",\"description\":\"Clear\"}]"},{"name":"candidate-a.txt","text":"Approved A"},{"name":"candidate-b.txt","text":"Approved B"}]}
```

The exact selected route and same role-sheet bytes must still match; changed selection or sheet requires a new explicit review. No file path expansion, configuration writes, retry, fallback, automatic invocation, or extra worker is provided. The parent rechecks project identity, owned sheet hash, parent and selected model, scope and exact endpoint before each request, then again before accepting the result. Each admitted request is a single POST to the selected numeric loopback endpoint with the exact model and no redirects. The four-request limit can consume quota or incur charges; each request is capped at 600 output tokens. There are three sequential snapshot reads and a final tool-free answer. A complete 3–6 criterion grade matrix uses compact [candidate, criterionOrdinal, score, line] tuples: A then B, in original rubric order, integer scores 0–2 and one-based exact candidate line numbers. The parent reconstructs exact full quotes from approved snapshots rather than asking the judge to repeat them. Each cited line must be nonempty, safe and at most 256 characters; candidates without any eligible line are refused before dispatch. The parent computes totals and winner/tie and returns one bounded, unverified grade receipt with reconstructed evidence, reviewed sheet hash and snapshot hashes. The output stays within the same four-request, 600-output-token ceiling; truncation, malformed/order-mismatched tuples, invalid lines, handoff, cancellation or timeout produce no aggregate. Provider and model execution outside this narrow transport, semantic score quality, multi-worker orchestration, Arena and the remaining Super Engineering Kit dispatch workflows are not established by deterministic tests. This is a separate opt-in experimental Cast command, not a formal pstack support promotion. The separate macOS RPC fixture below is the product-path acceptance gate for this command; previous native reviewer or benchmark results do not establish its acceptance.

## Verify

    node --test packages/super-agent-cast/test/index.test.mjs packages/super-agent-cast/test/dispatch-contract.test.mjs
    python3 -B packages/super-agent-cast/test/pi_native_smoke.py "$(command -v pi)"

The native test uses a disposable profile and loopback service. It verifies project install/removal, trust gating and one exact tool-free request with no project instructions, plus denied routes including a synthetic virtual router that must never receive the brief. The explicit opt-in native command fixture also verifies that seven denied invocations send no requests and that the positive case sends exactly two parent loopback requests, disclosing only the approved brief and actually read snapshot. The builder fixture checks a real isolated Pi read/write/completion sequence via three exact synthetic loopback requests, rejects seven denied invocations without a provider request, rejects early completion, verifies exact escaped 48,000-byte aggregate artifact output in RPC, and verifies no project artifact is written. A separate actual Pi Messages-compatible loopback fixture verifies the declared GLM route, retired/current/unknown/virtual rejection, different response identity and zero redirect-target requests. With the explicit native sandbox binary, it also exercises two reviewer and three builder Messages requests, exact artifact receipts, and identity/redirect denials for both native roles. None of the fixtures verifies a live provider or independently evaluates semantic quality.

Native Pi command and flag descriptions, safety notices and completion labels follow the same English/Chinese system-locale selection as Super Workbench (`LC_ALL`, `LC_MESSAGES`, `LANG`, then the runtime locale). Machine command names, reason codes, role and route identities, JSON artifacts and provider text stay unchanged. The self-contained `plugins/pi/ui-locale.mjs` is regenerated from the shared resolver by `python3 packages/azhou-agent-inspector/scripts/build-shared.py` from the Hub checkout.

The packaged dispatch contract correlates each terminal receipt to the current request generation, planned role, and exact route. A receiver identity is bound only when the native host supplies one; the Pi text-only path does not supply a native child identity. The native reviewer and explainer expose read_snapshot only while approved snapshots remain unread; they receive verified reads and answer directly without tools on the final request. Repeated, unapproved or unsolicited tool calls remain rejected. The explainer further checks exact source-line citations. Builder behavior and all receipt limits are unchanged. Receipts are in memory, not a persisted review or provider-identity claim. A failed or handed-off invocation exposes a fixed reason code (unavailable route, mismatched returned identity, provider error, invalid tool or response, incomplete evidence, or transport failure), not raw provider messages, endpoints or credentials. Cancellation and timeout retain their distinct terminal outcomes; a reason does not imply an upstream diagnosis or permit retries. The contract tests exercise wrong correlation, duplicate delivery, cancellation, stale completion, and ordered role receipts without enabling multi-role dispatch.
