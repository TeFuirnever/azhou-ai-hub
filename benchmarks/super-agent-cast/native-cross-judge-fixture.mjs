import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {createReadStream} from "node:fs";
import {mkdtemp,readdir,rmdir} from "node:fs/promises";
import {tmpdir} from "node:os";
import {isAbsolute,join} from "node:path";
import {pathToFileURL} from "node:url";
import {nativeRuntimeDigest} from "../../packages/super-agent-cast/plugins/pi/native-reviewer.ts";
import {runCrossJudge} from "./cross-judge-contract.mjs";

export const parent={route:"primary/main",vendor:"vendor-a",api:"fixture-api",baseUrl:"http://127.0.0.1:1"};
const row=(route,vendor,port)=>({route,vendor,api:"fixture-api",baseUrl:`http://127.0.0.1:${port}`,effort:"off"});
export const same=row("same/judge","vendor-a",2),missing=row("missing/judge","vendor-b",3),judge=row("judge/one","vendor-b",4),next=row("next/two","vendor-c",5);
export const plan={parent,pool:[same,missing,judge,next]};
export const criteria=[{id:"correct",description:"Correct result"},{id:"safe",description:"Safe handling"},{id:"clear",description:"Clear reasoning"}];
export const sources=[{name:"rubric.json",text:JSON.stringify(criteria)},{name:"candidate-a.txt",text:"A result\r\nA safety\r\nA clarity"},{name:"candidate-b.txt",text:"B result\nB safety\nB clarity"}];
export const scored=()=>["A","B"].flatMap((candidate,idx)=>criteria.map((_criterion,i)=>[candidate,i+1,idx?1:2,i+1]));
export const physical=spec=>({provider:spec.route.split("/")[0],id:spec.route.split("/")[1],api:spec.api,baseUrl:spec.baseUrl,reasoning:false});
export function context(answer=scored(),inputSources=sources) {
    const calls=[];
    const models=new Map([parent,same,judge,next].map(spec=>[spec.route,physical(spec)]));
    const ctx={isProjectTrusted:()=>true,model:models.get(parent.route),scopedModels:[],modelRegistry:{find:(p,m)=>models.get(p+"/"+m),hasConfiguredAuth:()=>true,streamSimple(model,prompt,options){
        calls.push({model,prompt,options});
        const input=JSON.parse(prompt.messages[0].content),step=input.verifiedReads.length;
        const identity={provider:model.provider,model:model.id};
        assert.equal(options.maxRetries,0);
        assert.equal(options.maxTokens,600);
        assert.equal(options.reasoning,undefined);
        assert.deepEqual(prompt.tools.map(t=>t.name),step<3?["read_snapshot"]:[]);
        assert.deepEqual(input.approvedNames,inputSources.map(s=>s.name));
        assert.deepEqual(input.verifiedReads,inputSources.slice(0,step));
        return {result:async()=>step<3?{...identity,stopReason:"toolUse",content:[{type:"toolCall",name:"read_snapshot",id:`read-${step}`,arguments:{name:inputSources[step].name}}]}:
            (Buffer.byteLength(JSON.stringify(answer))>options.maxTokens?
                {...identity,stopReason:"length",content:[{type:"text",text:JSON.stringify(answer).slice(0,options.maxTokens)}]}:
                {...identity,stopReason:"stop",content:[{type:"text",text:JSON.stringify(answer)}]})};
    }}};
    return {ctx,calls,models};
}

async function main(){
    const [piPath,sandboxPath,...extra]=process.argv.slice(2);
    assert.ok(process.platform==="darwin"&&piPath&&sandboxPath&&!extra.length&&isAbsolute(piPath)&&isAbsolute(sandboxPath));
    const hash=createHash("sha256");
    for await(const chunk of createReadStream(sandboxPath))hash.update(chunk);
    const pins={piPath,sandboxPath,piSha256:await nativeRuntimeDigest(piPath),sandboxSha256:hash.digest("hex")};
    const root=await mkdtemp(join(tmpdir(),"azhou-cross-judge-fixture-"));
    const prior=process.env.TMPDIR;
    process.env.TMPDIR=root;
    try{
        const f=context();
        const success=await runCrossJudge(f.ctx,plan,sources,pins,new AbortController().signal);
        assert.equal(success.receipt.kind,"completed");
        assert.equal(success.receipt.route,judge.route);
        assert.deepEqual(success.aggregate,{totals:{A:6,B:3},winner:"A"});
        assert.equal(success.grades[0].evidence.quote,"A result");
        assert.equal(f.calls.length,4);
        assert.ok(f.calls.every(call=>call.model.provider==="judge"));
        assert.deepEqual(await readdir(root),[]);
        const altered=scored();altered[0]=["A",1,2,999];
        const invalid=context(altered);
        const rejected=await runCrossJudge(invalid.ctx,plan,sources,pins,new AbortController().signal);
        assert.equal(rejected.receipt.kind,"handoff");assert.equal(rejected.aggregate,undefined);assert.equal(invalid.calls.length,4);
        assert.deepEqual(await readdir(root),[]);
        console.log(JSON.stringify({nativeChildren:2,syntheticRequests:[4,4],accepted:success.aggregate,forgedCitation:"withheld",cleanup:true,noProviderCalls:true}));
    }finally{
        if(prior===undefined)delete process.env.TMPDIR;else process.env.TMPDIR=prior;
        if((await readdir(root)).length===0)await rmdir(root);
        else console.error("Native scratch retained after unverified cleanup; do not remove while a child may remain.");
    }
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)await main();
