import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {createReadStream} from "node:fs";
import {runNativeReviewer,nativeRuntimeDigest} from "../plugins/pi/native-reviewer.ts";

const [piPath,sandboxPath]=process.argv.slice(2);
const digest=async path=>{const hash=createHash("sha256");for await(const chunk of createReadStream(path))hash.update(chunk);return hash.digest("hex");};
const [piSha256,sandboxSha256]=await Promise.all([nativeRuntimeDigest(piPath),digest(sandboxPath)]);
const request={requestId:"native-test",generation:1,roleId:"native-reviewer",receiverId:"receiver-1",route:"fixture/reviewer",
    brief:"Review an approved calculation.",sources:[{name:"invoice.py",text:"subtotal = 2400\n"},{name:"escaped.txt",text:"\\".repeat(16384)}]};
let observed=0;
const options={piPath,piSha256,sandboxPath,sandboxSha256, signal:new AbortController().signal,
    async bridge(actual,history){
        assert.deepEqual(actual,{...request,sources:[{name:"invoice.py"},{name:"escaped.txt"}]});observed++;
        if(!history.length)return {kind:"read",id:"read-1",name:"invoice.py"};
        assert.deepEqual(history[0],{id:"read-1",name:"invoice.py",text:"subtotal = 2400\n"});
        if(history.length===1)return {kind:"read",id:"read-2",name:"escaped.txt"};
        assert.deepEqual(history[1],{id:"read-2",name:"escaped.txt",text:"\\".repeat(16384)});
        return {kind:"completed",text:"The approved subtotal is 2400."};
    }};
const result=await runNativeReviewer(request,options);
assert.deepEqual(result,{kind:"completed",text:"The approved subtotal is 2400."});
assert.equal(observed,3);
for(const reply of [{kind:"read",id:"x",name:"../outside"},{kind:"write",id:"x",name:"invoice.py"},
    {kind:"completed",text:"unread"}]) {
    let calls=0;
    assert.deepEqual(await runNativeReviewer(request,{...options,bridge:async()=>{calls++;return reply;}}),{kind:"handoff",failureCode:reply.kind==="completed"?"incomplete_evidence":"invalid_tool"});
    assert.equal(calls,1);
}
for(const reply of [{kind:"read",id:"read-1",name:"invoice.py"},{kind:"completed",text:"x".repeat(6001)}]) {
    let calls=0;
    assert.deepEqual(await runNativeReviewer(request,{...options,bridge:async(_request,history)=>{
        calls++;return history.length?reply:{kind:"read",id:"read-1",name:"invoice.py"};
    }}),{kind:"handoff",failureCode:reply.kind==="completed"?"invalid_response":"invalid_tool"});
    assert.equal(calls,2);
}
let deniedCalls=0;
assert.deepEqual(await runNativeReviewer(request,{...options,sandboxSha256:"0".repeat(64),bridge:async()=>{deniedCalls++;return {kind:"handoff"};}}),{kind:"handoff",failureCode:"transport_failure"});
assert.equal(deniedCalls,0);
const prepareAbort=new AbortController();
const timer=setTimeout(()=>prepareAbort.abort(),10);
assert.deepEqual(await runNativeReviewer(request,{...options,signal:prepareAbort.signal,bridge:async()=>{deniedCalls++;return {kind:"handoff"};}}),{kind:"cancelled"});
clearTimeout(timer);
assert.equal(deniedCalls,0);
const aborted=new AbortController();
let cancelledCalls=0;
assert.deepEqual(await runNativeReviewer(request,{...options,signal:aborted.signal,bridge:async()=>{
    cancelledCalls++;aborted.abort();return {kind:"completed",text:"late"};
}}),{kind:"cancelled"});
assert.equal(cancelledCalls,1);
console.log("PASS: native worker mediated read and completed review using synthetic bridge; foreign/replay/write/unread/oversize/pin/cancel denied");
