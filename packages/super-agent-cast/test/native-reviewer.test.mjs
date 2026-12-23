import assert from "node:assert/strict";
import { test } from "node:test";
import { validateNativeRequest, validateBridgeReply, matchesNativeMailbox, runNativeReviewer } from "../plugins/pi/native-reviewer.ts";

const request = {
    requestId:"native-1",generation:1,roleId:"native-reviewer",receiverId:"receiver-1",route:"fixture/reviewer",
    brief:"Review the approved snapshot.",sources:[{name:"invoice.py",text:"subtotal = 2400\n"}],
};
test("native review accepts exact bounded source snapshots only",()=>{
    assert.ok(validateNativeRequest(request));
    for (const invalid of [
        {receiverId:undefined},{generation:0},{route:"parent"},{brief:""},{sources:[]},
        {sources:[{name:"../outside",text:"x"}]},{sources:[{name:".env",text:"x"}]},
        {sources:[{name:"invoice.py",text:"x"},{name:"INVOICE.PY",text:"y"}]},
        {sources:[{name:"invoice.py",text:"x".repeat(16385)}]},
    ]) assert.equal(validateNativeRequest({...request,...invalid}),false);
});
test("bridge can read only exact approved names and unique bounded tool IDs",()=>{
    const history=[{id:"read-1",name:"invoice.py",text:"subtotal = 2400\n"}];
    assert.equal(validateBridgeReply(request,[],{kind:"completed",text:"unread"}),undefined);
    assert.deepEqual(validateBridgeReply(request,[],{kind:"read",id:"read-1",name:"invoice.py"}),
        {kind:"read",id:"read-1",name:"invoice.py"});
    for (const reply of [
        {kind:"read",id:"read-1",name:"../outside"},{kind:"write",id:"x",name:"invoice.py"},
        {kind:"read",id:"read-1",name:"invoice.py"},{kind:"completed",text:""},
        {kind:"completed",text:"x".repeat(6001)},{kind:"completed",text:"x",route:"other"},
    ]) assert.equal(validateBridgeReply(request,history,reply),undefined);
});
test("invalid and aborted native requests cause zero process or bridge work",async()=>{
    let calls=0;
    const controller=new AbortController();controller.abort();
    const options={piPath:"/missing",piSha256:"a".repeat(64),sandboxPath:"/missing",sandboxSha256:"b".repeat(64),bridge:async()=>{calls++; return {kind:"completed",text:"bad"}},signal:controller.signal};
    assert.deepEqual(await runNativeReviewer({...request,receiverId:undefined},options),{kind:"handoff"});
    assert.deepEqual(await runNativeReviewer(request,options),{kind:"cancelled"});
    assert.equal(calls,0);
});

test("foreign nonce, role, generation, receiver or replay cannot cross the mailbox",()=>{
    const {brief,sources,...correlation}=request;
    const payload={nonce:"private-token",correlation,sequence:1,pid:process.pid+1,previous:null,canary:null};
    assert.equal(matchesNativeMailbox(payload,correlation,"private-token",1),true);
    for(const bad of [{nonce:"foreign"},{sequence:0},{pid:process.pid},{provider:"injected"},
        {correlation:{...correlation,receiverId:"other"}},{correlation:{...correlation,generation:2}},
        {correlation:{...correlation,route:"fixture/other"}},{correlation:{...correlation,roleId:"other"}}])
        assert.equal(matchesNativeMailbox({...payload,...bad},correlation,"private-token",1),false);
});
