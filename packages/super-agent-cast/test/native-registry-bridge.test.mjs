import assert from "node:assert/strict";
import {test} from "node:test";
import {createNativeRegistryBridge,createNativeBuilderRegistryBridge} from "../plugins/pi/native-registry-bridge.ts";
const model={provider:"fixture",id:"reviewer",api:"fixture-api"};
const request={requestId:"r",generation:1,roleId:"native-reviewer",receiverId:"x",route:"fixture/reviewer",
    brief:"Review approved invoice",sources:[{name:"invoice.py"}]};
const signal=new AbortController().signal;
function context(result) {
    const calls=[];
    return {calls,ctx:{isProjectTrusted:()=>true,model:{provider:"fixture",id:"primary"},scopedModels:[],
        modelRegistry:{find:()=>model,hasConfiguredAuth:()=>true,streamSimple(actual,context,options){
            calls.push({actual,context,options});return {result:async()=>result};
        }}}};
}
test("exact parent bridge forwards no unreviewed source bytes and uses only read_snapshot",async()=>{
    const fixture=context({provider:"fixture",model:"reviewer",stopReason:"toolUse",
        content:[{type:"toolCall",name:"read_snapshot",id:"read-1",arguments:{name:"invoice.py"}}]});
    const bridge=createNativeRegistryBridge(fixture.ctx,"fixture/reviewer");
    assert.deepEqual(await bridge(request,[],signal),{kind:"read",id:"read-1",name:"invoice.py"});
    const call=fixture.calls[0];
    assert.equal(call.actual,model);assert.deepEqual(call.context.tools.map(t=>t.name),["read_snapshot"]);
    assert.deepEqual(JSON.parse(call.context.messages[0].content).verifiedReads,[]);
    assert.equal(call.options.maxRetries,0);assert.equal(call.options.signal,signal);
    const result=await bridge(request,[{id:"read-1",name:"invoice.py",text:"subtotal=2400"}],signal);
    assert.equal(result.kind,"read");
    assert.deepEqual(JSON.parse(fixture.calls[1].context.messages[0].content).verifiedReads,[{name:"invoice.py",text:"subtotal=2400"}]);
});
test("bridge fails closed on mismatched route, alias, virtual route, arbitrary tool and multi-tool result",async()=>{
    const ok={provider:"fixture",model:"reviewer",stopReason:"stop",content:[{type:"text",text:"done"}]};
    for(const result of [{...ok,model:"other"},{...ok,responseModel:"alias"},
        {...ok,stopReason:"toolUse",content:[{type:"toolCall",name:"write",id:"x",arguments:{name:"invoice.py"}}]},
        {...ok,stopReason:"toolUse",content:[{type:"toolCall",name:"read_snapshot",id:"1",arguments:{name:"invoice.py"}},
            {type:"toolCall",name:"read_snapshot",id:"2",arguments:{name:"invoice.py"}}]}]){
        const f=context(result);assert.deepEqual(await createNativeRegistryBridge(f.ctx,"fixture/reviewer")(request,[],signal),{kind:"handoff"});
    }
    const f=context(ok);const bridge=createNativeRegistryBridge(f.ctx,"fixture/reviewer");
    assert.deepEqual(await bridge({...request,route:"fixture/other"},[],signal),{kind:"handoff"});
    assert.equal(f.calls.length,0);
    f.ctx.modelRegistry.find=()=>({...model,api:"pi-virtual"});
    assert.deepEqual(await bridge(request,[],signal),{kind:"handoff"});assert.equal(f.calls.length,0);
});

test("builder bridge exposes only exact approved read and write artifact tools",async()=>{
    const f=context({provider:"fixture",model:"reviewer",stopReason:"toolUse",
        content:[{type:"toolCall",name:"write_artifact",id:"write-1",arguments:{name:"result.txt",text:"2400"}}]});
    const bridge=createNativeBuilderRegistryBridge(f.ctx,"fixture/reviewer");
    const builder={...request,roleId:"native-builder",outputs:["result.txt"]};
    assert.deepEqual(await bridge(builder,[{kind:"read",id:"read-1",name:"invoice.py",text:"subtotal=2400"}],signal),
        {kind:"write",id:"write-1",name:"result.txt",text:"2400"});
    assert.deepEqual(f.calls[0].context.tools.map(tool=>tool.name),["read_snapshot","write_artifact"]);
    assert.deepEqual(JSON.parse(f.calls[0].context.messages[0].content),{role:"native-builder",brief:request.brief,
        approvedNames:["invoice.py"],verifiedReads:[{name:"invoice.py",text:"subtotal=2400"}],approvedOutputs:["result.txt"],verifiedWrites:[]});
    assert.deepEqual(await createNativeRegistryBridge(f.ctx,"fixture/reviewer")(request,[],signal),{kind:"handoff"});
});
