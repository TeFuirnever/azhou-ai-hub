import assert from "node:assert/strict";
import {createHash,randomUUID} from "node:crypto";
import {createReadStream} from "node:fs";
import {mkdtemp,mkdir,readdir,readFile,rmdir,unlink,writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {isAbsolute,join} from "node:path";
import {pathToFileURL} from "node:url";
import {createDispatch,dispatchReceipts,transitionDispatch} from "../../packages/super-agent-cast/plugins/pi/dispatch-contract.ts";
import {nativeRuntimeDigest,runNativeReviewer} from "../../packages/super-agent-cast/plugins/pi/native-reviewer.ts";
import {createNativeRegistryBridge} from "../../packages/super-agent-cast/plugins/pi/native-registry-bridge.ts";

const [piPath,sandboxPath,...extra]=process.argv.slice(2);
assert.ok(process.platform==="darwin" && piPath && sandboxPath && !extra.length && isAbsolute(piPath) && isAbsolute(sandboxPath));
const sha=value=>createHash("sha256").update(value).digest("hex");
const hash=createHash("sha256");
for await(const chunk of createReadStream(sandboxPath))hash.update(chunk);
const options={piPath,sandboxPath,piSha256:await nativeRuntimeDigest(piPath),sandboxSha256:hash.digest("hex")};
const upstream=await readFile(new URL("../../packages/pstack-agent-harness/pstack/skills/how/SKILL.md",import.meta.url),"utf8");
const question="How do quantity validation, reservation and state ownership work together?";
const seniorBrief="You are writing an architectural explanation for a senior engineer. Explore the codebase and write an explanation that a senior engineer unfamiliar with this area could read and walk away with a solid mental model. They should understand the architecture well enough to start working in it confidently. You have read-only access to the codebase.";
assert.ok(upstream.includes("> "+seniorBrief));
const brief=question+"\n"+seniorBrief+"\nUse only the three approved snapshots. Return the named ownership and flow evidence with file and line citations.";
const sourceBodies=Object.freeze({
    "api.mjs":"import {reserve} from './reserve.mjs';\nexport function handle(quantity) {\n    if (!Number.isInteger(quantity) || quantity <= 0) return {status:400};\n    return reserve(quantity);\n}\n",
    "reserve.mjs":"import {stock,saveStock} from './store.mjs';\nexport function reserve(quantity) {\n    const balance=stock();\n    if (quantity > balance) return {status:409};\n    saveStock(balance-quantity);\n    return {status:200,balance:stock()};\n}\n",
    "store.mjs":"let balance=5;\nexport function stock() { return balance; }\nexport function saveStock(value) { balance=value; }\n",
});
const fixture=await mkdtemp(join(tmpdir(),"azhou-how-fixture-"));
const project=join(fixture,"synthetic-project");
await mkdir(project);
const priorTmpdir=process.env.TMPDIR;
process.env.TMPDIR=fixture;

const claimSpecs=Object.freeze([
    ["validation","api.mjs","if (!Number.isInteger(quantity) || quantity <= 0) return {status:400};",3],
    ["delegation","api.mjs","return reserve(quantity);",4],
    ["stock-check","reserve.mjs","if (quantity > balance) return {status:409};",4],
    ["mutation","reserve.mjs","saveStock(balance-quantity);",5],
    ["state-owner","store.mjs","let balance=5;",1],
    ["state-writer","store.mjs","export function saveStock(value) { balance=value; }",3],
]);

function explain(reads){
    return claimSpecs.map(([id,file,code])=>{
        const source=reads.find(read=>read.name===file);
        assert.ok(source,"missing approved read");
        const lines=source.text.split("\n");
        const matches=lines.flatMap((line,index)=>line.trim()===code?[index+1]:[]);
        assert.equal(matches.length,1,"ambiguous or absent evidence");
        return {id,file,line:matches[0],quote:lines[matches[0]-1].trim(),sha256:sha(source.text)};
    });
}

function accept(receipt,sources){
    assert.equal(receipt.kind,"completed");
    const claims=JSON.parse(receipt.text);
    assert.equal(claims.length,claimSpecs.length);
    for(const [[id,file,code,line],claim] of claimSpecs.map((spec,index)=>[spec,claims[index]])){
        const source=sources.find(item=>item.name===file);
        assert.deepEqual(claim,{id,file,line,quote:code,sha256:sha(source.text)});
        assert.equal(source.text.split("\n")[line-1].trim(),code);
    }
    return claims;
}

async function run(mode,sources){
    const correlation=Object.freeze({requestId:randomUUID(),generation:1,roleId:"how-explainer",receiverId:randomUUID(),route:"fixture-how/explainer"});
    let state=createDispatch({requestId:correlation.requestId,generation:1,roles:[correlation]});
    state=transitionDispatch(state,{...correlation,kind:"started"});
    const model={provider:"fixture-how",id:"explainer",api:"fixture-api"};
    const reads=[];
    let calls=0;
    const history=[];
    const ctx={isProjectTrusted:()=>true,model:{provider:"primary",id:"primary"},scopedModels:[],
        modelRegistry:{find:()=>model,hasConfiguredAuth:()=>true,streamSimple(actual,prompt,requestOptions){
            assert.equal(actual,model);
            assert.equal(requestOptions.maxRetries,0);
            const input=JSON.parse(prompt.messages[0].content);
            const step=calls++;
            assert.equal(input.role,correlation.roleId);
            assert.equal(input.brief,brief);
            assert.deepEqual(input.approvedNames,sources.map(source=>source.name));
            assert.deepEqual(input.verifiedReads,sources.slice(0,step));
            assert.deepEqual(prompt.tools.map(tool=>tool.name),step<sources.length?["read_snapshot"]:[]);
            history.push(input.verifiedReads.map(read=>sha(read.text)));
            return {result:async()=>{
                const identity={provider:model.provider,model:model.id};
                if(mode==="foreign" && step===1)return {...identity,stopReason:"toolUse",content:[{type:"toolCall",name:"read_snapshot",id:"foreign",arguments:{name:"outside.mjs"}}]};
                if(mode==="early" && step===1)return {...identity,stopReason:"stop",content:[{type:"text",text:"early unsupported explanation"}]};
                if(step<sources.length)return {...identity,stopReason:"toolUse",content:[{type:"toolCall",name:"read_snapshot",id:"read-"+step,arguments:{name:sources[step].name}}]};
                reads.push(...input.verifiedReads);
                const claims=explain(input.verifiedReads);
                if(mode==="wrong-citation")claims[0]={...claims[0],line:1};
                return {...identity,stopReason:"stop",content:[{type:"text",text:JSON.stringify(claims)}]};
            }};
        }}};
    const request=Object.freeze({...correlation,brief,sources});
    const outcome=await runNativeReviewer(request,{...options,signal:new AbortController().signal,bridge:createNativeRegistryBridge(ctx,correlation.route,model)});
    state=transitionDispatch(state,{...correlation,...outcome});
    const [receipt]=dispatchReceipts(state);
    console.log(JSON.stringify({mode,calls,receipt:receipt.kind,failureCode:receipt.failureCode??null}));
    assert.equal(receipt.requestId,correlation.requestId);
    assert.equal(receipt.generation,correlation.generation);
    assert.equal(receipt.receiverId,correlation.receiverId);
    assert.equal(receipt.route,correlation.route);
    assert.equal(receipt.roleId,correlation.roleId);
    assert.deepEqual(history,Array.from({length:calls},(_,step)=>sources.slice(0,step).map(source=>sha(source.text))));
    if(mode==="pass"){
        assert.equal(calls,4);
        assert.deepEqual(reads,sources);
        const claims=accept(receipt,sources);
        assert.equal(claims.length,claimSpecs.length);
        for(const patch of [{sha256:"0".repeat(64)},{id:"unobserved"}]){
            const alteredClaims=[{...claims[0],...patch},...claims.slice(1)];
            assert.throws(()=>accept({...receipt,text:JSON.stringify(alteredClaims)},sources),{name:"AssertionError"});
        }
    }else if(mode==="wrong-citation"){
        assert.equal(calls,4);
        assert.equal(receipt.kind,"completed");
        assert.throws(()=>accept(receipt,sources),{name:"AssertionError"});
    }else{
        assert.equal(calls,2);
        assert.equal(receipt.kind,"handoff");
        assert.equal(receipt.failureCode,mode==="foreign"?"invalid_tool":"incomplete_evidence");
    }
    assert.deepEqual(await readdir(fixture),["synthetic-project"]);
    console.log(JSON.stringify({mode,calls,receipt:receipt.kind,accepted:mode==="pass",cleanup:true}));
}

try{
    for(const [name,body] of Object.entries(sourceBodies))await writeFile(join(project,name),body,{flag:"wx"});
    const sources=Object.freeze(await Promise.all(Object.keys(sourceBodies).map(async name=>Object.freeze({name,text:await readFile(join(project,name),"utf8")}))));
    const {handle}=await import(pathToFileURL(join(project,"api.mjs")).href);
    const {stock}=await import(pathToFileURL(join(project,"store.mjs")).href);
    assert.equal(stock(),5);
    for(const quantity of [0,-1,1.5]){
        assert.deepEqual(handle(quantity),{status:400});
        assert.equal(stock(),5);
    }
    assert.deepEqual(handle(2),{status:200,balance:3});
    assert.equal(stock(),3);
    assert.deepEqual(handle(6),{status:409});
    assert.equal(stock(),3);
    const missing=sources.slice(0,2);
    assert.throws(()=>explain(missing),{name:"AssertionError"});
    const altered=sources.map(source=>source.name==="api.mjs"?{...source,text:source.text.replace("quantity <= 0","quantity < 0")}:source);
    assert.throws(()=>explain(altered),{name:"AssertionError"});
    for(const mode of ["pass","wrong-citation","foreign","early"])await run(mode,sources);
    for(const source of sources)assert.equal(await readFile(join(project,source.name),"utf8"),source.text);
    console.log(JSON.stringify({behavior:"pass",sourceSha:sources.map(source=>({name:source.name,sha256:sha(source.text)})),upstreamSha:sha(upstream),noProviderCalls:true}));
}finally{
    if(priorTmpdir===undefined)delete process.env.TMPDIR;
    else process.env.TMPDIR=priorTmpdir;
    for(const name of Object.keys(sourceBodies))await unlink(join(project,name));
    await rmdir(project);
    if((await readdir(fixture)).length===0)await rmdir(fixture);
    else console.error("Native scratch retained after unverified cleanup; do not remove while a child may remain.");
}
