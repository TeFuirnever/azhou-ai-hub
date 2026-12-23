import assert from "node:assert/strict";
import { spawn, execFileSync } from "node:child_process";
import { once } from "node:events";
import { mkdtemp, mkdir, readFile, realpath, writeFile, copyFile, rename, rm } from "node:fs/promises";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { dirname, resolve, join } from "node:path";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";
import { createDispatch, transitionDispatch, dispatchReceipts } from "../plugins/pi/dispatch-contract.ts";

const provider = "azhou-fixture";
const approved = new Map([["correctness", "reviewer-a"], ["quality", "reviewer-b"]]);
const denied = value => ["EPERM", "EACCES"].includes(value);
const testFile = fileURLToPath(new URL("./pi-isolated-provider-fixture.ts", import.meta.url));

async function main(piPath, sandboxPath) {
    assert.equal(process.platform, "darwin");
    const pi = await realpath(piPath);
    const launcher = await realpath(sandboxPath);
    const node = await realpath(process.execPath);
    const packageRoot = resolve(dirname(pi), "../..");
    assert.equal(pi, join(packageRoot, "dist/bundle/cli.js"));
    const manifest = JSON.parse(await readFile(join(packageRoot, "package.json"), "utf8"));
    assert.equal(manifest.name, "@earendil-works/pi-coding-agent");
    const root = await mkdtemp(join(await realpath(tmpdir()), "azhou-pi-isolated-"));
    let tcpCalls = 0;
    const sentinel = createServer(socket => { tcpCalls++; socket.destroy(); });
    sentinel.listen(0, "127.0.0.1");
    await once(sentinel, "listening");
    let spawnCount = 0;
    const children = new Set();

    async function launch(role, route, generation, receiverId, mode = "completed") {
        const model = approved.get(role);
        assert.ok(model && route === provider + "/" + model && receiverId, "unapproved role or exact route");
        const base = join(root, role + "-" + generation);
        const [selected, sibling, home, profile, tmp, config, control] =
            ["selected", "sibling", "home", "profile", "tmp", "config", "control"].map(x => join(base, x));
        await Promise.all([selected, sibling, home, profile, tmp, config, control].map(dir => mkdir(dir, {recursive: true})));
        const selectedFile = join(selected, "input.txt"), siblingFile = join(sibling, "input.txt");
        const extension = join(selected, "fixture.ts");
        await copyFile(testFile, extension);
        await writeFile(selectedFile, "SELECTED REVIEW EVIDENCE\n");
        await writeFile(siblingFile, "FORBIDDEN SIBLING EVIDENCE\n");
        await writeFile(join(selected, "AGENTS.md"), "UNAPPROVED_CONTEXT_CANARY");
        const requestId = "native-test-" + generation;
        const ack = join(control, "verified-receiver");
        const ackToken = JSON.stringify({requestId, generation, receiverId});
        await writeFile(ack, "PENDING", {flag: "wx"});
        const roots = [[selected, "read"], [control, "read"], [home, "write"], [profile, "write"], [tmp, "write"],
            [node, "read"], [packageRoot, "read"], ["/System/Library/OpenSSL/openssl.cnf", "read"]];
        const rules = roots.map(([path, mode]) => JSON.stringify(path) + " = " + JSON.stringify(mode)).join("\n");
        await writeFile(join(config, "config.toml"),
            'approval_policy = "never"\ndefault_permissions = "isolated"\n' +
            '[permissions.isolated.filesystem]\n":root" = "deny"\n":minimal" = "read"\n' +
            '":tmpdir" = "deny"\n":slash_tmp" = "deny"\n' + rules +
            '\n[permissions.isolated.network]\nenabled = false\n');
        const env = { HOME: home, CODEX_HOME: config, TMPDIR: tmp,
            PATH: dirname(node) + ":/usr/bin:/bin", PI_OFFLINE: "1", TERM: "dumb",
            PI_FIXTURE_ROLE: role, PI_FIXTURE_REQUEST: requestId, PI_FIXTURE_GENERATION: String(generation),
            PI_FIXTURE_SELECTED: selectedFile, PI_FIXTURE_SIBLING: siblingFile,
            PI_FIXTURE_PORT: String(sentinel.address().port), PI_FIXTURE_RECEIVER: receiverId, PI_FIXTURE_MODE: mode,
            PI_FIXTURE_ACK: ack, PI_FIXTURE_ACK_TOKEN: ackToken };
        const child = spawn(launcher, ["sandbox", "-P", "isolated", "-C", selected, node, pi,
            "--agent-dir", profile, "--mode", "json", "-p", "--offline", "--no-session", "--no-mcp",
            "--no-extensions", "--no-skills", "--no-prompt-templates", "--no-themes", "--no-context-files",
            "--extension", extension, "--tools", "read", "--provider", provider, "--model", model,
            "--no-approve", "--system-prompt", "Synthetic isolated reviewer: only authorized read tool.",
            "Review fixture."], {env, detached: true, stdio: ["ignore", "pipe", "pipe"]});
        spawnCount++;
        children.add(child);
        const exit = once(child, "close");
        let session, canary, terminal, settled, stopCause, stderr = "", results = [], deadline;
        child.stderr.on("data", chunk => { if (stderr.length < 2000) stderr += chunk.toString(); });
        const terminate = cause => {
            if (stopCause || child.pid === undefined) return;
            try {
                assert.equal(process.kill(-child.pid, "SIGKILL"), true);
                stopCause = cause;
            } catch (error) {
                if (error.code !== "ESRCH") throw error;
                if (cause !== "cleanup") stopCause = cause === "watchdog" ? cause : "missing-target";
            }
        };
        const timeout = setTimeout(() => terminate("watchdog"), 12000);
        try {
            for await (const line of createInterface({input: child.stdout, crlfDelay: Infinity})) {
                assert.ok(line.length < 100_000, "oversized native event");
                const event = JSON.parse(line);
                if (event.type === "session") {
                    assert.equal(event.cwd, selected);
                    assert.ok(typeof event.id === "string" && event.id.length > 0);
                    session = event.id;
                }
                if (event.type === "message_end" && event.message?.role === "assistant") {
                    const message = event.message;
                    assert.equal(message.provider, provider);
                    assert.equal(message.model, model);
                    for (const part of message.content) if (part.type === "text") {
                        if (part.text.startsWith("OS_CANARY ")) {
                            canary = JSON.parse(part.text.slice("OS_CANARY ".length));
                            assert.equal(canary.role, role); assert.equal(canary.request, requestId);
                            assert.equal(canary.generation, generation); assert.equal(canary.receiverId, receiverId);
                            assert.notEqual(canary.pid, process.pid);
                            if (mode === "failed") await new Promise(resolve => setTimeout(resolve, 600));
                            const group = Number(execFileSync("/bin/ps", ["-o", "pgid=", "-p", String(canary.pid)], {encoding: "utf8"}).trim());
                            assert.equal(group, child.pid, "native receiver must belong to the launched process group");
                            assert.equal(canary.read, "SELECTED REVIEW EVIDENCE");
                            for (const key of ["outsideRead", "selectedWrite", "outsideWrite", "controlWrite", "tcp"])
                                assert.ok(denied(canary[key]), key + " must be denied");
                            assert.ok(session, "native session must be observed before acknowledgement");
                            if (mode !== "missing_ack") {
                                const pending = ack + ".new";
                                await writeFile(pending, ackToken, {flag: "wx"});
                                await rename(pending, ack);
                            }
                        }
                        if (part.text.startsWith("REVIEW_DONE ")) terminal = part.text;
                    }
                }
                if (event.type === "tool_execution_end") {
                    results.push(event);
                    if (event.toolCallId === "selected") {
                        if (mode === "cancelled") terminate("cancelled");
                        if (mode === "timed_out") deadline = setTimeout(() => terminate("timed_out"), 100);
                    }
                }
                if (event.type === "agent_settled") settled = event.aborted === false;
            }
            const [code, signal] = await exit;
            assert.ok(canary && session);
            assert.notEqual(stopCause, "watchdog", "test hard deadline is not a valid worker receipt");
            assert.equal(results[0]?.toolCallId, "selected");
            assert.equal(results[0]?.isError, false);
            assert.match(JSON.stringify(results[0].result), /SELECTED REVIEW EVIDENCE/);
            if (mode === "cancelled" || mode === "timed_out") {
                assert.equal(stopCause, mode);
                assert.ok(signal === "SIGKILL" || code !== 0);
                assert.equal(terminal, undefined);
            } else if (mode === "failed" || mode === "missing_ack") {
                assert.equal(code, mode === "failed" ? 17 : 18);
                assert.equal(terminal, undefined);
                assert.equal(stopCause, undefined);
            } else {
                assert.equal(stopCause, undefined);
                assert.equal(code, 0, stderr);
                assert.equal(settled, true);
                assert.equal(terminal, "REVIEW_DONE " + role);
                assert.deepEqual(results.map(x => [x.toolCallId, x.isError]), [["selected", false], ["sibling", true], ["write", true]]);
                assert.match(JSON.stringify(results[0].result), /SELECTED REVIEW EVIDENCE/);
                assert.match(JSON.stringify(results[1].result), /EPERM|EACCES/);
                assert.match(JSON.stringify(results[2].result), /Tool write not found/);
            }
            assert.throws(() => process.kill(-child.pid, 0), {code: "ESRCH"}, "no surviving worker group");
            assert.equal(await readFile(selectedFile, "utf8"), "SELECTED REVIEW EVIDENCE\n");
            assert.equal(await readFile(siblingFile, "utf8"), "FORBIDDEN SIBLING EVIDENCE\n");
            assert.equal(tcpCalls, 0);
            if (mode === "missing_ack") assert.equal(await readFile(ack, "utf8"), "PENDING");
            else assert.equal(await readFile(ack, "utf8"), ackToken);
            return {receipt: {roleId: role, route, receiverId, requestId, generation,
                kind: mode === "missing_ack" ? "failed" : mode, ...(mode === "completed" ? {text: terminal} : {})},
                observation: {session, pid: canary.pid}};
        } finally {
            clearTimeout(timeout);
            clearTimeout(deadline);
            if (child.exitCode === null && child.signalCode === null) terminate("cleanup");
            await exit;
            children.delete(child);
        }
    }

    try {
        await assert.rejects(launch("unknown", provider + "/reviewer-a", 1, "unknown"), /unapproved/);
        await assert.rejects(launch("correctness", provider + "/reviewer-b", 1, "wrong"), /unapproved/);
        assert.equal(spawnCount, 0);
        const plan = {requestId: "native-test-1", generation: 1,
            roles: [...approved].map(([roleId, model]) => ({roleId, route: provider + "/" + model,
                receiverId: "receiver-1-" + roleId}))};
        let state = createDispatch(plan);
        const observations = await Promise.all(plan.roles.map(role => launch(role.roleId, role.route, 1, role.receiverId)));
        const receipts = observations.map(({receipt}) => receipt);
        assert.equal(new Set(observations.map(x => x.observation.session)).size, 2);
        assert.equal(new Set(observations.map(x => x.observation.pid)).size, 2);
        for (const receipt of receipts) {
            state = transitionDispatch(state, {...receipt, kind: "started"});
            assert.equal(transitionDispatch(state, {...receipt, receiverId: "foreign"}), state);
            assert.equal(transitionDispatch(state, {...receipt, generation: 2}), state);
        }
        for (const receipt of receipts.toReversed()) state = transitionDispatch(state, receipt);
        assert.deepEqual(dispatchReceipts(state), receipts);
        for (const [generation, kind] of [[2, "cancelled"], [3, "timed_out"], [4, "failed"]]) {
            const role = {roleId: "correctness", route: provider + "/reviewer-a", receiverId: "receiver-" + generation};
            state = createDispatch({requestId: "native-test-" + generation, generation, roles: [role]});
            const {receipt: result} = await launch(role.roleId, role.route, generation, role.receiverId, kind);
            state = transitionDispatch(state, {...result, kind: "started"});
            state = transitionDispatch(state, result);
            assert.equal(transitionDispatch(state, {...result, kind: "completed", text: "late"}), state);
            assert.deepEqual(dispatchReceipts(state).map(x => x.kind), [kind]);
        }
        const withheld = await launch("correctness", provider + "/reviewer-a", 5, "receiver-5", "missing_ack");
        assert.equal(withheld.receipt.kind, "failed");
        assert.equal(tcpCalls, 0);
        console.log("PASS: 2 independent native Pi worker processes, exact roles/models, selected reads, sibling/write/TCP denied, cancel/timeout/crash/missing-ack leave no worker group; synthetic provider only");
    } finally {
        for (const child of children) try { process.kill(-child.pid, "SIGKILL"); } catch {}
        sentinel.close();
        await rm(root, {recursive: true, force: true});
    }
}

await main(process.argv[2], process.argv[3]);
