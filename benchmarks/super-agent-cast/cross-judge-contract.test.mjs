import assert from "node:assert/strict";
import {test} from "node:test";
import {runCrossJudge,selectCrossJudge} from "./cross-judge-contract.mjs";

import {parent,same,judge,next,plan,sources,scored,physical,context} from "./native-cross-judge-fixture.mjs";

async function simulatedTransport(request,options) {
    const history=[],inner=new AbortController();
    if(options.signal.aborted)inner.abort();
    options.signal.addEventListener("abort",()=>inner.abort(),{once:true});
    const {sources,...correlation}=request;
    for(let i=0;i<4;i++){
        const result=await options.bridge({...correlation,sources:sources.map(({name})=>({name}))},history,inner.signal);
        if(result.kind!=="read")return result;
        history.push({id:result.id,name:result.name,text:sources.find(s=>s.name===result.name).text});
    }
    return {kind:"handoff"};
}
const run=(fixture,options={})=>runCrossJudge(fixture.ctx,options.plan??plan,options.sources??sources,{},options.signal??new AbortController().signal,options.transport??simulatedTransport);

test("ordered route selects exactly first available different declared vendor; no hidden capability promotion",()=>{
    const f=context();
    assert.equal(selectCrossJudge(f.ctx,plan)?.route.label,judge.route);
    for(const modified of [
        {...plan,parent:{...parent,vendor:"Vendor-A"}},
        {...plan,pool:[same,{...judge,vendor:"vendor-a"}]},
        {...plan,pool:[judge,{...judge,vendor:"vendor-c"}]},
        {...plan,pool:[{...judge,route:"judge/auto"},next]},
        {...plan,pool:[{...judge,route:"judge/router/auto"},next]},
        {...plan,pool:[{...judge,route:"judge/router/inherit-parent"},next]},
        {...plan,pool:[{...judge,effort:"high"},next]},
        {...plan,parent:{...parent,baseUrl:"http://127.0.0.1:999"}},
    ])assert.equal(selectCrossJudge(f.ctx,modified),undefined);
    assert.equal(f.calls.length,0);
    f.ctx.scopedModels=[{model:f.models.get(parent.route)},{model:f.models.get(judge.route),thinkingLevel:"high"},{model:f.models.get(next.route),thinkingLevel:"off"}];
    assert.equal(selectCrossJudge(f.ctx,plan)?.route.label,next.route);
    f.ctx.isProjectTrusted=()=>false;
    assert.equal(selectCrossJudge(f.ctx,plan),undefined);
});

test("exact bridge reads three approved snapshots, verifies criteria and computes A/B totals itself",async()=>{
    const f=context();const result=await run(f);
    assert.equal(result.receipt.kind,"completed");
    assert.equal(result.receipt.route,judge.route);
    assert.deepEqual(result.aggregate,{totals:{A:6,B:3},winner:"A"});
    assert.deepEqual(result.grades[0],{candidate:"A",criterion:"correct",score:2,evidence:{name:"candidate-a.txt",line:1,quote:"A result"}});
    assert.equal(f.calls.length,4);
    assert.ok(f.calls.every(c=>c.model.provider==="judge"));
    const tied=context(scored().map(([candidate,ordinal,_score,line])=>[candidate,ordinal,1,line]));
    assert.deepEqual((await run(tied)).aggregate,{totals:{A:3,B:3},winner:"tie"});
});

test("malformed, incomplete or foreign grade records withhold aggregate",async()=>{
    const values=scored();
    for(const answer of [values.slice(1),[...values,values[0]],values.map((x,i)=>i?x:["A",1,2.5,1]),
        values.map((x,i)=>i?x:["B",1,2,1]),values.map((x,i)=>i?x:["A",1,2,999]),
        values.map((x,i)=>i?x:["A",2,2,1]),values.map((x,i)=>i?x:["A",1,2,1,"forged"]),
        values.map((x,i)=>i?x:[["A"],1,2,1]),values.map((x,i)=>i?x:["A",1,2,"1"]),
        values.map((x,i)=>i?x:["A",1,2,0]),values.map((x,i)=>i?x:["A",1,2,1.5]),
        [values[1],values[0],...values.slice(2)],new Array(values.length),
        {scores:values,winner:"B"}]){
        const f=context(answer);const result=await run(f);
        assert.equal(result.receipt.kind,"handoff");assert.equal(result.aggregate,undefined);assert.equal(f.calls.length,4);
    }
    const f=context();const bad=await run(f,{sources:[...sources.slice(0,2),{name:"unapproved.txt",text:"secret"}]});
    assert.equal(bad.aggregate,undefined);assert.equal(f.calls.length,0);
});

test("route drift, cancellation, forged completion or provider failure never reroutes or aggregates",async()=>{
    for(const mode of ["drift","cancel","provider-error","forged"]){
        const f=context(),controller=new AbortController();const stream=f.ctx.modelRegistry.streamSimple;
        f.ctx.modelRegistry.streamSimple=(...args)=>{
            const result=stream(...args);
            if(mode==="drift")f.models.set(judge.route,{...physical(judge),baseUrl:"http://127.0.0.1:99"});
            if(mode==="cancel")controller.abort();
            if(mode==="provider-error")throw Error("provider private detail");
            return result;
        };
        const result=await run(f,{signal:controller.signal,...(mode==="forged"?{transport:async()=>({kind:"completed",text:JSON.stringify(scored())})}:{})});
        assert.equal(result.aggregate,undefined);
        assert.notEqual(result.receipt?.kind,"completed");
        assert.equal(f.calls.length,mode==="forged"?0:1);
        assert.ok(f.calls.every(c=>c.model.provider==="judge"));
    }
});


test("actual native transport cannot run on Linux and never calls the synthetic registry",{skip:process.platform==="darwin"},async()=>{
    const f=context();
    const result=await runCrossJudge(f.ctx,plan,sources,{piPath:"/not-present",sandboxPath:"/not-present",piSha256:"0".repeat(64),sandboxSha256:"0".repeat(64)},new AbortController().signal);
    assert.equal(result.receipt.kind,"handoff");assert.equal(result.aggregate,undefined);assert.equal(f.calls.length,0);
});

test("extra bridge callback after final and mismatched snapshot receipts cannot preserve aggregate",async()=>{
    for(const mode of ["extra","forged-read"]){
        const f=context();
        const transport=async(request,options)=>{
            const history=[],inner=new AbortController(),{sources,...correlation}=request;
            const envelope={...correlation,sources:sources.map(({name})=>({name}))};
            let result;
            for(let i=0;i<4;i++){
                result=await options.bridge(envelope,history,inner.signal);
                if(result.kind!=="read")break;
                history.push({id:result.id,name:result.name,text:mode==="forged-read"?"forged":sources.find(s=>s.name===result.name).text});
            }
            if(mode==="extra")assert.equal((await options.bridge(envelope,history,inner.signal)).kind,"handoff");
            return result;
        };
        const result=await run(f,{transport});
        assert.equal(result.aggregate,undefined);assert.notEqual(result.receipt.kind,"completed");
        assert.equal(f.calls.length,mode==="extra"?4:1);
    }
});


test("sparse snapshot and receipt arrays do not stand in for approved evidence",async()=>{
    const f=context(),sparseInput=new Array(3);
    assert.equal((await run(f,{sources:sparseInput})).aggregate,undefined);
    assert.equal(f.calls.length,0);
    for(const mode of ["sources","history"]){
        const f=context();
        const transport=async(request,options)=>{
            const inner=new AbortController(),{sources,...correlation}=request;
            for(let i=0;i<4;i++){
                const names=mode==="sources"?new Array(sources.length):sources.map(({name})=>({name}));
                const result=await options.bridge({...correlation,sources:names},new Array(i),inner.signal);
                if(result.kind!=="read")return result;
            }
            return {kind:"handoff"};
        };
        const result=await run(f,{transport});
        assert.equal(result.aggregate,undefined);assert.equal(result.receipt.kind,"handoff");
        assert.equal(f.calls.length,mode==="sources"?0:1);
    }
});


test("overlapping callbacks and late calls after a handoff do not start extra requests",async()=>{
    const f=context();
    const transport=async(request,options)=>{
        const inner=new AbortController(),{sources,...correlation}=request;
        const envelope={...correlation,sources:sources.map(({name})=>({name}))};
        const results=await Promise.all([options.bridge(envelope,[],inner.signal),options.bridge(envelope,[],inner.signal)]);
        assert.ok(results.every(result=>result.kind==="handoff"));
        return {kind:"handoff"};
    };
    const result=await run(f,{transport});
    assert.equal(result.aggregate,undefined);assert.equal(result.receipt.kind,"handoff");assert.equal(f.calls.length,0);
    let late;
    const delayed=context();
    const stopped=await run(delayed,{transport:async(request,options)=>{
        const {sources,...correlation}=request;
        late=()=>options.bridge({...correlation,sources:sources.map(({name})=>({name}))},[],new AbortController().signal);
        return {kind:"handoff"};
    }});
    assert.equal(stopped.receipt.kind,"handoff");assert.equal((await late()).kind,"handoff");assert.equal(delayed.calls.length,0);
});

test("six criteria and long approved lines complete within the existing 600-token wire budget",async()=>{
    const rubric=Array.from({length:6},(_,i)=>({id:"criterion-"+i,description:"Criterion "+i}));
    const fixture=[{name:"rubric.json",text:JSON.stringify(rubric)},
        {name:"candidate-a.txt",text:"9".repeat(255)},
        {name:"candidate-b.txt",text:"汉".repeat(128)+"\\".repeat(128)}];
    const compact=["A","B"].flatMap((candidate,i)=>rubric.map((_criterion,j)=>[candidate,j+1,i?1:2,1]));
    assert.ok(Buffer.byteLength(JSON.stringify(compact))<600);
    const f=context(compact,fixture);
    const result=await run(f,{sources:fixture});
    assert.equal(result.receipt?.kind,"completed");
    assert.deepEqual(result.aggregate,{totals:{A:12,B:6},winner:"A"});
    assert.equal(result.grades.length,12);
    assert.ok(result.grades.every((grade,i)=>grade.evidence.quote===fixture[i<6?1:2].text));
    assert.ok(Buffer.byteLength(JSON.stringify(result.grades))>600);
    assert.equal(f.calls.length,4);
    assert.ok(f.calls.every(call=>call.options.maxTokens===600));
});
test("source without any eligible evidence line is refused before a request",async()=>{
    for(const text of ["", "   ", "9".repeat(257), "bad\u202eevidence"]){
        const fixture=[sources[0],{...sources[1],text},sources[2]];
        const f=context([],fixture);
        const result=await run(f,{sources:fixture});
        assert.equal(result.aggregate,undefined);
        assert.equal(f.calls.length,0);
    }
});


test("selected blank, unsafe and overlong lines fail even when a candidate has other eligible evidence",async()=>{
    for(const text of ["valid\n   ","valid\nbad\u202eevidence","valid\n"+"9".repeat(257)]){
        const fixture=[sources[0],{...sources[1],text},sources[2]];
        const rows=scored().map((row,i)=>i<3?["A",i+1,2,2]:row);
        const result=await run(context(rows,fixture),{sources:fixture});
        assert.equal(result.receipt.kind,"handoff");
        assert.equal(result.aggregate,undefined);
    }
});
