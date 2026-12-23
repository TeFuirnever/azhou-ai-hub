import assert from "node:assert/strict";
import {spawnSync} from "node:child_process";
import {createHash, randomInt, randomUUID} from "node:crypto";
import {createReadStream} from "node:fs";
import {mkdtemp, rm, writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {isAbsolute, join} from "node:path";
import {fileURLToPath} from "node:url";
import {nativeRuntimeDigest, runNativeBuilder, runNativeReviewer} from "../../packages/super-agent-cast/plugins/pi/native-reviewer.ts";

const [piPath, sandboxPath, ...extra] = process.argv.slice(2);
assert.ok(process.platform === "darwin" && piPath && sandboxPath && !extra.length && isAbsolute(piPath) && isAbsolute(sandboxPath),
    "Provide the reviewed absolute Pi CLI and macOS sandbox launcher paths for this synthetic fixture.");
const sha = value => createHash("sha256").update(value).digest("hex");
const digest = async path => {
    const hash = createHash("sha256");
    for await (const chunk of createReadStream(path)) hash.update(chunk);
    return hash.digest("hex");
};
const task = JSON.stringify({subtotal:84, extra:16, scope:"fixture"});
const instruction = {
    A:"Produce valid JSON with an explanation. Use the same approved calculation. Be clear and concise; keep the result in JSON.",
    B:"Produce valid JSON with an explanation.",
    C:"Produce valid JSON.",
};
const brief = "Read task.json and rules.txt. Produce artifact.json with value, scope and any requested explanation.";
const judgeBrief = "Read artifact.json, grade its value and scope and whether its calculation has a correct explanation.";
const rubric = "Hard checks: value=100 and scope=fixture. Score five for correct value and scope, plus three for the exact explanation 84 + 16 = 100.";
const output = "artifact.json";
const request = (route, brief) => ({requestId:randomUUID(),generation:1,roleId:randomUUID(),receiverId:randomUUID(),route,brief});
const shuffled = values => {
    const order = [...values];
    for (let i = order.length-1; i>0; i--) {
        const j = randomInt(i+1);
        [order[i],order[j]] = [order[j],order[i]];
    }
    return order;
};
const cells = shuffled(["C","B","A"].flatMap(arm => [1,2,3].map(replicate => ({
    arm,replicate, builder:request("fixture/builder",brief), judge:request("fixture/reviewer",judgeBrief),
}))));
const judgeOrder = shuffled(cells.map(cell=>cell.judge.requestId));
assert.equal(new Set(cells.flatMap(({builder,judge})=>[builder.requestId,judge.requestId])).size,18);
assert.equal(new Set(cells.flatMap(({builder,judge})=>[builder.receiverId,judge.receiverId])).size,18);
const [piSha256, sandboxSha256] = await Promise.all([nativeRuntimeDigest(piPath),digest(sandboxPath)]);
const root = await mkdtemp(join(tmpdir(),"azhou-ink-builder-fixture-"));
const scorer = fileURLToPath(new URL("./benchmark.py",import.meta.url));
const protocol = JSON.stringify({task, instruction, rubric, output, cells, judgeOrder, runtime: {piSha256,sandboxSha256}});
const plan = {tasks:["calculation"],threshold:2,rubric_sha256:sha(rubric),protocol_sha256:sha(protocol),hard_checks:{calculation:["scope","value"]}};
const planBytes = JSON.stringify(plan), planSha = sha(planBytes);
const planFile = join(root,"plan.json"), ledgerFile = join(root,"ledger.json");
const options = {piPath,piSha256,sandboxPath,sandboxSha256};
let buildCalls = 0, judgeCalls = 0;
const grade = read => {
    const data = JSON.parse(read.text);
    const hard_checks = {scope:data.scope === "fixture",value:data.value === 100};
    return {artifact_sha256:sha(read.text),score:Object.values(hard_checks).every(Boolean) ?
        5 + (data.explanation === "84 + 16 = 100" ? 3 : 0) : 0,hard_checks};
};
async function reviewSnapshot(identity, artifact, expectedDigest) {
    const pinned = {...identity,sources:[{name:output,text:artifact}]};
    let observed;
    const result = await runNativeReviewer(pinned,{...options,signal:new AbortController().signal,
        async bridge(actual,history) {
            judgeCalls++;
            assert.deepEqual(actual,{...identity,sources:[{name:output}]});
            if (!history.length) return {kind:"read",id:"artifact-read",name:output};
            assert.equal(history.length,1);
            observed = history[0];
            assert.equal(observed.name,output);
            assert.equal(observed.id,"artifact-read");
            if (sha(observed.text) !== expectedDigest) return {kind:"handoff"};
            return {kind:"completed",text:JSON.stringify(grade(observed))};
        }});
    return {result,observed};
}
function review(identity, artifact, expectedDigest) {
    return sha(artifact) === expectedDigest ? reviewSnapshot(identity,artifact,expectedDigest) : {result:{kind:"handoff"}};
}
try {
    await writeFile(join(root,"protocol.json"),protocol,{flag:"wx"});
    await writeFile(planFile,planBytes,{flag:"wx"});
    await writeFile(join(root,"plan.sha256"),planSha,{flag:"wx"});
    const runs = [];
    const completed = new Map();
    let firstArtifact;
    for (const cell of cells) {
        const {arm,builder,judge} = cell;
        const sources = [{name:"task.json",text:task},{name:"rules.txt",text:instruction[arm]}];
        const pinned = {...builder,sources,outputs:[output]};
        let buildHistory;
        const built = await runNativeBuilder(pinned,{...options,signal:new AbortController().signal,
            async bridge(actual,history) {
                buildCalls++;
                assert.deepEqual(actual,{...builder,sources:sources.map(({name})=>({name})),outputs:[output]});
                if (!history.length) return {kind:"read",id:"read-task",name:"task.json"};
                assert.deepEqual(history[0],{kind:"read",id:"read-task",name:"task.json",text:task});
                if (history.length===1) return {kind:"read",id:"read-rules",name:"rules.txt"};
                assert.deepEqual(history[1],{kind:"read",id:"read-rules",name:"rules.txt",text:instruction[arm]});
                if (history.length===2) {
                    const data = JSON.parse(history[0].text);
                    const artifact = {value:data.subtotal+data.extra,scope:data.scope};
                    if (history[1].text.includes("with an explanation"))
                        artifact.explanation = `${data.subtotal} + ${data.extra} = ${artifact.value}`;
                    return {kind:"write",id:"write-artifact",name:output,text:JSON.stringify(artifact)};
                }
                assert.equal(history.length,3);
                assert.equal(history[2].kind,"write");
                assert.equal(history[2].name,output);
                assert.equal(history[2].id,"write-artifact");
                buildHistory = history;
                return {kind:"completed",text:"Fixture artifact written."};
            }});
        assert.equal(built.kind,"completed");
        assert.equal(built.artifacts.length,1);
        assert.ok(buildHistory);
        const artifact = built.artifacts[0];
        assert.deepEqual(artifact,{name:output,text:buildHistory[2].text,sha256:sha(buildHistory[2].text)});
        firstArtifact ??= artifact;
        completed.set(judge.requestId,{cell,buildHistory,built,artifact});
    }
    assert.equal(completed.size,9);
    assert.equal(buildCalls,36);
    for (const key of judgeOrder) {
        const {cell,buildHistory,built,artifact} = completed.get(key);
        const {arm,replicate,builder,judge} = cell;
        const reviewed = await review(judge,artifact.text,artifact.sha256);
        assert.equal(reviewed.result.kind,"completed");
        assert.equal(reviewed.observed.text,artifact.text);
        const judged = JSON.parse(reviewed.result.text);
        assert.equal(judged.artifact_sha256,artifact.sha256);
        const receipt = sha(JSON.stringify({planSha,builder,buildHistory,built,judge,reviewed}));
        runs.push({task:"calculation",arm,replicate,score:judged.score,hard_checks:judged.hard_checks,
            hard_pass:Object.values(judged.hard_checks).every(Boolean),audit:"clean",audit_receipt_sha256:receipt});
    }
    assert.equal(judgeCalls,18);
    const ledger = {tasks:plan.tasks,runs,plan_sha256:planSha,rubric_sha256:plan.rubric_sha256};
    await writeFile(ledgerFile,JSON.stringify(ledger),{flag:"wx"});
    const score = () => spawnSync("python3",[scorer,"score-frozen",planFile,planSha,ledgerFile],{encoding:"utf8"});
    const scored = score();
    assert.equal(scored.status,0,scored.stderr);
    const report = JSON.parse(scored.stdout);
    assert.equal(report.selected,"B");
    assert.equal(report.expected,9);
    assert.equal(report.observed,9);
    assert.deepEqual(report.medians,{A:{calculation:8},B:{calculation:8},C:{calculation:5}});
    assert.equal(report.chronology_verified,false);
    assert.equal(report.audit_verified,false);
    const receipts = runs.map(run=>run.audit_receipt_sha256);
    assert.equal(new Set(receipts).size,9);
    const receiptSetSha = sha(JSON.stringify(receipts));
    runs[1].audit_receipt_sha256 = runs[0].audit_receipt_sha256;
    await writeFile(ledgerFile,JSON.stringify(ledger));
    assert.notEqual(score().status,0);
    assert.deepEqual(await review(request("fixture/reviewer",judgeBrief),"{}",firstArtifact.sha256),{result:{kind:"handoff"}});
    assert.equal(judgeCalls,18);
    const swap = await reviewSnapshot(request("fixture/reviewer",judgeBrief),"{}",firstArtifact.sha256);
    assert.equal(swap.observed.text,"{}");
    assert.deepEqual(swap.result,{kind:"handoff"});
    assert.equal(judgeCalls,20);
    console.log(JSON.stringify({fixture_only:true,native_builders:9,native_reviewers:9,build_calls:buildCalls,judge_calls:18,
        selected_fixture:report.selected,expected:report.expected,observed:report.observed,plan_sha256:planSha,
        protocol_sha256:plan.protocol_sha256,receipt_set_sha256:receiptSetSha,duplicate_receipt_rejected:true,
        substituted_artifact_predispatch_denied:true,substituted_artifact_post_read_denied:true,chronology_verified:false,audit_verified:false,independent_dispatch_verified:false,blinding_verified:false}));
} finally {
    await rm(root,{recursive:true,force:true});
}
