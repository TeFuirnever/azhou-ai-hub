import assert from "node:assert/strict";
import {createHash,randomUUID} from "node:crypto";
import {createReadStream} from "node:fs";
import {mkdtemp,readdir,readFile,rmdir} from "node:fs/promises";
import {tmpdir} from "node:os";
import {isAbsolute,join} from "node:path";
import {createDispatch,dispatchReceipts,transitionDispatch} from "../../packages/super-agent-cast/plugins/pi/dispatch-contract.ts";
import {nativeRuntimeDigest,runNativeReviewer} from "../../packages/super-agent-cast/plugins/pi/native-reviewer.ts";
import {createNativeRegistryBridge} from "../../packages/super-agent-cast/plugins/pi/native-registry-bridge.ts";

const [piPath,sandboxPath,...extra]=process.argv.slice(2);
assert.ok(process.platform==="darwin" && piPath && sandboxPath && !extra.length && isAbsolute(piPath) && isAbsolute(sandboxPath));
const sha=value=>createHash("sha256").update(value).digest("hex");
const launcherDigest=async path=>{
    const hash=createHash("sha256");
    for await(const chunk of createReadStream(path))hash.update(chunk);
    return hash.digest("hex");
};
const options={piPath,sandboxPath,piSha256:await nativeRuntimeDigest(piPath),sandboxSha256:await launcherDigest(sandboxPath)};
const upstream=new URL("../../packages/pstack-agent-harness/components/thermos/skills/",import.meta.url);
const toolkit=new URL("../../packages/cursor-toolkit/upstream/thermos/skills/",import.meta.url);
const rubricNames=["thermo-nuclear-review","thermo-nuclear-code-quality-review"];
const roles=await Promise.all(rubricNames.map(async (name,index)=>{
    const bytes=await readFile(new URL(name+"/SKILL.md",upstream));
    assert.deepEqual(bytes,await readFile(new URL(name+"/SKILL.md",toolkit)));
    assert.ok(bytes.length<=16_384);
    return Object.freeze({roleId:index===0?"security":"quality",route:"fixture-"+index+"/reviewer",
        rubric:bytes.toString("utf8"),rubricSha:sha(bytes)});
}));
assert.ok(Buffer.byteLength(roles[1].rubric)>12_000);
const scope=Object.freeze({name:"scope.diff",text:"diff --git a/counter.ts b/counter.ts\n@@ -1 +1 @@\n-export const count=1;\n+export const count=0;\n"});
const scopeSha=sha(scope.text);
const commonFinding={file:"counter.ts",line:1,id:"counter-regression"};
const fixture=await mkdtemp(join(tmpdir(),"azhou-thermos-fixture-"));
const priorTmpdir=process.env.TMPDIR;
process.env.TMPDIR=fixture;

function collect(receipts){
    if(receipts.length!==roles.length || receipts.some(row=>row.kind!=="completed"))return undefined;
    const findings=new Map();
    for(const row of receipts){
        const parsed=JSON.parse(row.text);
        assert.equal(parsed.scopeSha,scopeSha);
        assert.equal(parsed.rubricSha,roles.find(role=>role.roleId===row.roleId).rubricSha);
        for(const finding of parsed.findings){
            const key=JSON.stringify(finding);
            const entry=findings.get(key)??{...finding,roles:[]};
            entry.roles.push(row.roleId);
            findings.set(key,entry);
        }
    }
    return [...findings.values()];
}

async function run(mode){
    const plan=Object.freeze({requestId:randomUUID(),generation:1,roles:Object.freeze(roles.map(role=>
        Object.freeze({roleId:role.roleId,route:role.route,receiverId:randomUUID()})))});
    let state=createDispatch(plan);
    const controllers=roles.map(()=>new AbortController());
    const arrivals=new Set(), callCounts=[0,0], readHistory=[[],[]];
    let release;
    const gate=new Promise(resolve=>release=resolve);
    let overlap=false;
    const workers=roles.map(async (role,index)=>{
        const correlation={...plan.roles[index],requestId:plan.requestId,generation:plan.generation};
        const sources=Object.freeze([scope,Object.freeze({name:"rubric.md",text:role.rubric})]);
        const signal=controllers[index].signal;
        const model={provider:"fixture-"+index,id:"reviewer",api:"fixture-api"};
        const ctx={isProjectTrusted:()=>true,model:{provider:"primary",id:"primary"},scopedModels:[],
            modelRegistry:{find:()=>model,hasConfiguredAuth:()=>true,streamSimple(actual,prompt,requestOptions){
                assert.equal(actual,model);
                assert.equal(requestOptions.maxRetries,0);
                const input=JSON.parse(prompt.messages[0].content);
                const step=callCounts[index]++;
                assert.equal(input.role,role.roleId);
                assert.deepEqual(input.approvedNames,["scope.diff","rubric.md"]);
                assert.equal(input.verifiedReads.length,step);
                assert.deepEqual(prompt.tools.map(tool=>tool.name),step<2?["read_snapshot"]:[]);
                for(let n=0;n<step;n++){
                    assert.equal(input.verifiedReads[n].name,sources[n].name);
                    assert.equal(sha(input.verifiedReads[n].text),sha(sources[n].text));
                }
                readHistory[index].push(input.verifiedReads.map(item=>sha(item.text)));
                return {result:async()=>{
                    if(step===0){
                        arrivals.add(role.roleId);
                        if(arrivals.size===2){
                            const dirs=await readdir(fixture);
                            assert.equal(dirs.filter(name=>name.startsWith("azhou-native-review-")).length,2);
                            assert.deepEqual(callCounts,[1,1]);
                            assert.deepEqual(dispatchReceipts(state),[]);
                            overlap=true;
                            if(mode==="cancel")controllers[1].abort();
                            release();
                        }
                        await gate;
                    }
                    const identity={provider:model.provider,model:model.id};
                    if(mode==="fail" && index===1 && step===1)
                        return {...identity,stopReason:"toolUse",content:[{type:"toolCall",name:"read_snapshot",id:"foreign",arguments:{name:"not-approved"}}]};
                    if(step<2)return {...identity,stopReason:"toolUse",content:[{type:"toolCall",name:"read_snapshot",id:"read-"+step,arguments:{name:sources[step].name}}]};
                    return {...identity,stopReason:"stop",content:[{type:"text",text:JSON.stringify({
                        scopeSha,rubricSha:role.rubricSha,findings:[commonFinding,{file:"counter.ts",line:1,id:role.roleId}]})}]};
                }};
            }}};
        state=transitionDispatch(state,{...correlation,kind:"started"});
        const request=Object.freeze({...correlation,brief:"Review the approved diff against the exact approved role rubric. Return evidence.",sources});
        const outcome=await runNativeReviewer(request,{...options,signal,bridge:createNativeRegistryBridge(ctx,role.route,model)});
        state=transitionDispatch(state,{...correlation,...outcome});
        return outcome;
    });
    const outcomes=await Promise.all(workers);
    assert.ok(overlap,mode+" did not observe both native children reaching bridge before either ended");
    assert.equal(arrivals.size,2);
    const receipts=dispatchReceipts(state);
    const remainingScratch=(await readdir(fixture)).length;
    console.log(JSON.stringify({mode,receiptKinds:receipts.map(row=>row.kind),callCounts,remainingScratch}));
    assert.deepEqual(receipts.map(row=>row.roleId),plan.roles.map(row=>row.roleId));
    assert.deepEqual(receipts.map(row=>row.receiverId),plan.roles.map(row=>row.receiverId));
    assert.equal(new Set(receipts.map(row=>row.receiverId)).size,2);
    assert.deepEqual(receipts.map(row=>row.route),plan.roles.map(row=>row.route));
    assert.deepEqual(receipts.map(row=>row.kind),mode==="pass"?["completed","completed"]:mode==="fail"?["completed","handoff"]:["completed","cancelled"]);
    assert.deepEqual(callCounts,mode==="pass"?[3,3]:mode==="fail"?[3,2]:[3,1]);
    assert.deepEqual(readHistory[0],[[],[scopeSha],[scopeSha,roles[0].rubricSha]]);
    assert.deepEqual(readHistory[1],mode==="pass"?[[],[scopeSha],[scopeSha,roles[1].rubricSha]]:mode==="fail"?[[],[scopeSha]]:[[]]);
    const aggregate=collect(receipts);
    if(mode==="pass"){
        assert.equal(aggregate.length,3);
        assert.deepEqual(aggregate,[{...commonFinding,roles:["security","quality"]},
            {file:"counter.ts",line:1,id:"security",roles:["security"]},
            {file:"counter.ts",line:1,id:"quality",roles:["quality"]}]);
        assert.ok(outcomes.every(row=>row.kind==="completed"));
    } else {
        assert.equal(aggregate,undefined);
        if(mode==="fail")assert.equal(receipts[1].failureCode,"invalid_tool");
        const terminal=state;
        state=transitionDispatch(state,{...receipts[1],kind:"completed",text:"late"});
        assert.equal(state,terminal);
    }
    assert.equal(remainingScratch,0);
    console.log(JSON.stringify({mode,overlap,scopeSha,rubricSha:roles.map(role=>role.rubricSha),callCounts,
        outcomes:receipts.map(row=>row.kind),aggregateCount:aggregate?.length??null,cleanup:true}));
}

try{
    for(const mode of ["pass","fail","cancel"])await run(mode);
}finally{
    if(priorTmpdir===undefined)delete process.env.TMPDIR;
    else process.env.TMPDIR=priorTmpdir;
    if((await readdir(fixture)).length===0)await rmdir(fixture);
    else console.error("Native scratch retained after unverified cleanup; do not remove while a child may remain.");
}
