import assert from "node:assert/strict";
import { test } from "node:test";
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";
import {mkdtemp,mkdir,writeFile,rm,readFile,chmod,symlink} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {nativeRuntimeDigest,copyPinnedNativeRuntime} from "../plugins/pi/native-runtime-pin.ts";
import { validateNativeRequest, validateBridgeReply, matchesNativeMailbox, copyPinnedLauncher, runNativeReviewer, validateNativeBuilderRequest, validateBuilderReply, runNativeBuilder } from "../plugins/pi/native-reviewer.ts";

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
        {sources:[{name:"invoice.py",text:"x".repeat(16385)}]},{brief:"\ud800"},
        {sources:[{name:"invoice.py",text:"\udc00"}]},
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
    const options={piPath:join(tmpdir(),"missing"),piSha256:"a".repeat(64),sandboxPath:join(tmpdir(),"missing"),sandboxSha256:"b".repeat(64),bridge:async()=>{calls++; return {kind:"completed",text:"bad"}},signal:controller.signal};
    assert.deepEqual(await runNativeReviewer({...request,receiverId:undefined},options),{kind:"handoff",failureCode:"invalid_response"});
    assert.deepEqual(await runNativeReviewer(request,options),{kind:"cancelled"});
    assert.equal(calls,0);
});

test("unsupported hosts hand off active native requests but cancel pre-aborted ones",async()=>{
    let calls=0;
    const active=new AbortController();
    const cancelled=new AbortController();cancelled.abort();
    const options={piPath:join(tmpdir(),"missing"),piSha256:"a".repeat(64),sandboxPath:join(tmpdir(),"missing"),sandboxSha256:"b".repeat(64),bridge:async()=>{calls++;return {kind:"handoff"}},signal:active.signal};
    for(const platform of ["linux","win32"]){
        const original=Object.getOwnPropertyDescriptor(process,"platform");
        Object.defineProperty(process,"platform",{...original,value:platform});
        try {
            assert.deepEqual(await runNativeReviewer(request,options),{kind:"handoff",failureCode:"transport_failure"});
            assert.deepEqual(await runNativeReviewer(request,{...options,signal:cancelled.signal}),{kind:"cancelled"});
            assert.deepEqual(await runNativeReviewer({...request,receiverId:undefined},{...options,signal:cancelled.signal}),{kind:"handoff",failureCode:"invalid_response"});
        } finally {Object.defineProperty(process,"platform",original);}
    }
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

test("runtime pin covers loader targets and copied bytes, not only 160-byte CLI",{skip:process.platform==="win32"},async()=>{
    const root=await mkdtemp(join(tmpdir(),"azhou-pin-test-"));
    try {
        const source=join(root,"node_modules","@earendil-works","pi-coding-agent"),bundle=join(source,"dist/bundle");
        await mkdir(bundle,{recursive:true});
        await writeFile(join(source,"package.json"),JSON.stringify({name:"@earendil-works/pi-coding-agent"}));
        const pi=join(bundle,"cli.js"),runtime=join(bundle,"cli-runtime.js");
        await writeFile(pi,'import "./cli-runtime.js";');
        await writeFile(runtime,"export const review=1;");
        await symlink("cli-runtime.js",join(bundle,"runtime-link"));
        const approved=await nativeRuntimeDigest(pi);
        await chmod(runtime,0o700);
        assert.notEqual(await nativeRuntimeDigest(pi),approved);
        await chmod(runtime,0o600);
        assert.equal(await nativeRuntimeDigest(pi),approved);
        const copyRoot=join(root,"copy","node_modules","@earendil-works","pi-coding-agent");
        await mkdir(join(copyRoot,".."),{recursive:true});
        const copied=await copyPinnedNativeRuntime(pi,copyRoot,approved);
        assert.equal(await readFile(join(copyRoot,"dist","bundle","runtime-link"),"utf8"),"export const review=1;");
        assert.ok(copied);
        assert.equal(await nativeRuntimeDigest(copied),approved);
        await writeFile(join(copyRoot,"dist","bundle","cli-runtime.js"),"export const review=3;");
        assert.notEqual(await nativeRuntimeDigest(copied),approved);
        await writeFile(runtime,"export const review=2;");
        assert.notEqual(await nativeRuntimeDigest(pi),approved);
        assert.equal(await copyPinnedNativeRuntime(pi,join(root,"rejected"),approved),undefined);
        assert.equal(await readFile(pi,"utf8"),'import "./cli-runtime.js";');
        await symlink(join(root,"not-private"),join(bundle,"escape"));
        await assert.rejects(nativeRuntimeDigest(pi),/link escapes package/);
    } finally {await rm(root,{recursive:true,force:true});}
});
test("max escaped source bytes remain valid within exact mailbox envelope bound",()=>{
    const source={name:"escaped.txt",text:"\\".repeat(16384)};
    assert.equal(Buffer.byteLength(source.text),16384);
    assert.equal(validateNativeRequest({...request,sources:[source]}),true);
    assert.equal(validateNativeRequest({...request,sources:[{...source,text:source.text+"x"}]}),false);
});

test("launcher pin rejects nonregular paths and never reopens swapped source after copy",{skip:process.platform==="win32"},async()=>{
    const root=await mkdtemp(join(tmpdir(),"azhou-launcher-pin-"));
    try {
        const binary=join(root,"launcher"),copy=join(root,"copy");
        const bytes=Buffer.from("cffaedfe001122334455","hex");
        const expected=createHash("sha256").update(bytes).digest("hex");
        await writeFile(binary,bytes,{mode:0o700});
        assert.equal(await copyPinnedLauncher(binary,copy,expected),true);
        await writeFile(binary,Buffer.from("cffaedfe00000000","hex"));
        assert.deepEqual(await readFile(copy),bytes);
        assert.equal(await copyPinnedLauncher(binary,join(root,"changed"),expected),false);
        if(process.platform==="darwin"){
            const fifo=join(root,"fifo");
            execFileSync("/usr/bin/mkfifo",[fifo]);
            assert.equal(await copyPinnedLauncher(fifo,join(root,"forbidden"),expected),false);
        }
    } finally {await rm(root,{recursive:true,force:true});}
});

const buildRequest={...request,roleId:"native-builder",outputs:["result.txt","notes.txt"]};
const read={kind:"read",id:"read-1",name:"invoice.py",text:"subtotal = 2400\n"};
const write={kind:"write",id:"write-1",name:"result.txt",text:"2400\n"};

test("builder requires a bounded unambiguous output manifest",()=>{
    assert.equal(validateNativeBuilderRequest(buildRequest),true);
    for(const outputs of [[],["../escape"],[".env"],["AGENTS.md"],["x","X"],["a/b"],["a","b","c","d","e"]])
        assert.equal(validateNativeBuilderRequest({...buildRequest,outputs}),false);
});
test("builder reads all sources before one write per approved output and completion",()=>{
    assert.equal(validateBuilderReply(buildRequest,[],write),undefined);
    assert.deepEqual(validateBuilderReply(buildRequest,[read],write),write);
    assert.equal(validateBuilderReply(buildRequest,[read],{...write,name:"elsewhere"}),undefined);
    assert.equal(validateBuilderReply(buildRequest,[read],{...write,id:"read-1"}),undefined);
    assert.equal(validateBuilderReply(buildRequest,[read],{...write,text:"x".repeat(16385)}),undefined);
    assert.equal(validateBuilderReply(buildRequest,[read],{...write,text:"\ud800"}),undefined);
    assert.equal(validateBuilderReply(buildRequest,[read,write],{...write,id:"write-2"}),undefined);
    assert.equal(validateBuilderReply(buildRequest,[read,write],{kind:"completed",text:"done"}),undefined);
    assert.deepEqual(validateBuilderReply(buildRequest,[read,write,{...write,id:"write-2",name:"notes.txt"}],
        {kind:"completed",text:"done"}),{kind:"completed",text:"done"});
});
test("invalid or pre-cancelled builder never starts bridge and returns no artifact",async()=>{
    const cancelled=new AbortController();cancelled.abort();
    let calls=0;
    const options={piPath:join(tmpdir(),"missing"),piSha256:"a".repeat(64),sandboxPath:join(tmpdir(),"missing"),
        sandboxSha256:"b".repeat(64),bridge:async()=>{calls++;return {kind:"handoff"}},signal:cancelled.signal};
    assert.deepEqual(await runNativeBuilder({...buildRequest,outputs:[]},options),{kind:"handoff",failureCode:"invalid_response"});
    assert.deepEqual(await runNativeBuilder(buildRequest,options),{kind:"cancelled"});
    assert.equal(calls,0);
});

test("bridge handoff forwards only an allowlisted code, not arbitrary provider detail",()=>{
    assert.deepEqual(validateBridgeReply(request,[],{kind:"handoff",failureCode:"reported_model_mismatch"}),
        {kind:"handoff",failureCode:"reported_model_mismatch"});
    for(const value of [{kind:"handoff",failureCode:"secret URL"},{kind:"handoff",failureCode:"provider_error",detail:"private"}]){
        assert.equal(validateBridgeReply(request,[],value),undefined);
        assert.equal(validateBuilderReply({...request,outputs:["result.txt"]},[],value),undefined);
    }
});
