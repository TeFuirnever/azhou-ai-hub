import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {createReadStream} from "node:fs";
import {mkdtemp,readdir,readFile,writeFile,rmdir} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {runNativeBuilder,nativeRuntimeDigest} from "../plugins/pi/native-reviewer.ts";

const [piPath,sandboxPath]=process.argv.slice(2);
const digest=async path=>{const hash=createHash("sha256");for await(const chunk of createReadStream(path))hash.update(chunk);return hash.digest("hex");};
const [piSha256,sandboxSha256]=await Promise.all([nativeRuntimeDigest(piPath),digest(sandboxPath)]);
const request={requestId:"native-build-test",generation:1,roleId:"native-builder",receiverId:"receiver-builder",route:"fixture/builder",
    brief:"Produce the approved calculation.",sources:[{name:"invoice.py",text:"subtotal = 2400\n"}],outputs:["result.txt","escaped.txt"]};
const read={kind:"read",id:"read-1",name:"invoice.py"};
const write={kind:"write",id:"write-1",name:"result.txt",text:"2400\n"};
const escaped={kind:"write",id:"write-2",name:"escaped.txt",text:"\\".repeat(16384)};
const completed={kind:"completed",text:"Created both approved artifacts."};
const options={piPath,piSha256,sandboxPath,sandboxSha256,signal:new AbortController().signal};
const result=await runNativeBuilder(request,{...options,async bridge(actual,history){
    assert.deepEqual(actual,{...request,sources:[{name:"invoice.py"}]});
    if(history.length===0)return read;
    assert.deepEqual(history[0],{...read,text:request.sources[0].text});
    if(history.length===1)return write;
    assert.deepEqual(history[1],write);
    if(history.length===2)return escaped;
    assert.deepEqual(history[2],escaped);
    return completed;
}});
const artifacts=[write,escaped].map(({name,text})=>({name,text,sha256:createHash("sha256").update(text).digest("hex")}));
assert.deepEqual(result,{...completed,artifacts});
assert.ok(Object.isFrozen(result.artifacts));
assert.ok(result.artifacts.every(Object.isFrozen));
for(const next of [
    [{...write,name:"../outside"}],
    [completed],
    [write,{...write,id:"duplicate"}],
    [write,{...escaped,text:"x".repeat(16385)}],
]){
    let calls=0;
    const denied=await runNativeBuilder(request,{...options,async bridge(_actual,history){calls++;return history.length?next[history.length-1]:read;}});
    assert.deepEqual(denied,{kind:"handoff",failureCode:next[0].kind==="completed"?"incomplete_evidence":"invalid_tool"});
    assert.equal(calls,next.length+1);
}
const cancelled=new AbortController();
assert.deepEqual(await runNativeBuilder(request,{...options,signal:cancelled.signal,async bridge(_actual,history){
    if(!history.length)return read;
    if(history.length===1)return write;
    cancelled.abort();
    return completed;
}}),{kind:"cancelled"});
const fixture=await mkdtemp(join(tmpdir(),"azhou-builder-tamper-"));
const previousTmpdir=process.env.TMPDIR;
try {
    process.env.TMPDIR=fixture;
    let tamperPerformed=false;
    const drifted=await runNativeBuilder(request,{...options,async bridge(_actual,history){
        if(!history.length)return read;
        if(history.length===1)return write;
        if(history.length===2)return escaped;
        assert.equal(history.length,3);
        assert.deepEqual(history[1],write);
        assert.deepEqual(history[2],escaped);
        const roots=await readdir(fixture,{withFileTypes:true});
        assert.equal(roots.length,1);
        assert.ok(roots[0].isDirectory() && roots[0].name.startsWith("azhou-native-review-"));
        const target=join(fixture,roots[0].name,"artifacts","output-0.txt");
        assert.equal(await readFile(target,"utf8"),write.text);
        await writeFile(target,"2401\n");
        assert.equal(await readFile(target,"utf8"),"2401\n");
        tamperPerformed=true;
        return completed;
    }});
    assert.equal(tamperPerformed,true,"actual equal-length artifact drift must occur after verified writes");
    assert.deepEqual(drifted,{kind:"failed",failureCode:"transport_failure"});
} finally {
    if(previousTmpdir===undefined)delete process.env.TMPDIR;
    else process.env.TMPDIR=previousTmpdir;
    assert.deepEqual(await readdir(fixture),[]);
    await rmdir(fixture);
}
let calls=0;
assert.deepEqual(await runNativeBuilder(request,{...options,sandboxSha256:"0".repeat(64),async bridge(){calls++;return completed;}}),{kind:"handoff",failureCode:"transport_failure"});
assert.equal(calls,0);
console.log("PASS: native builder mediated read/write, exact artifacts and denied invalid output/replay/cancel/pin using synthetic bridge");
