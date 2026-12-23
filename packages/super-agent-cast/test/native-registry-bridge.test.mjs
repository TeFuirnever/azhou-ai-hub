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
    assert.deepEqual(result,{kind:"handoff",failureCode:"invalid_tool"});
    assert.deepEqual(fixture.calls[1].context.tools,[]);
    assert.deepEqual(JSON.parse(fixture.calls[1].context.messages[0].content).verifiedReads,[{name:"invoice.py",text:"subtotal=2400"}]);
});
test("bridge fails closed on mismatched route, alias, virtual route, arbitrary tool and multi-tool result",async()=>{
    const ok={provider:"fixture",model:"reviewer",stopReason:"stop",content:[{type:"text",text:"done"}]};
    for(const result of [{...ok,model:"other"},{...ok,responseModel:"alias"},
        {...ok,stopReason:"toolUse",content:[{type:"toolCall",name:"write",id:"x",arguments:{name:"invoice.py"}}]},
        {...ok,stopReason:"toolUse",content:[{type:"toolCall",name:"read_snapshot",id:"1",arguments:{name:"invoice.py"}},
            {type:"toolCall",name:"read_snapshot",id:"2",arguments:{name:"invoice.py"}}]}]){
        const f=context(result);assert.deepEqual(await createNativeRegistryBridge(f.ctx,"fixture/reviewer")(request,[],signal),{kind:"handoff",failureCode:result.model!==ok.model?"response_identity_mismatch":result.responseModel!==undefined?"reported_model_mismatch":"invalid_tool"});
    }
    const f=context(ok);const bridge=createNativeRegistryBridge(f.ctx,"fixture/reviewer");
    assert.deepEqual(await bridge({...request,route:"fixture/other"},[],signal),{kind:"handoff",failureCode:"route_unavailable"});
    assert.equal(f.calls.length,0);
    f.ctx.modelRegistry.find=()=>({...model,api:"pi-virtual"});
    assert.deepEqual(await bridge(request,[],signal),{kind:"handoff",failureCode:"route_unavailable"});assert.equal(f.calls.length,0);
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
    assert.deepEqual(await createNativeRegistryBridge(f.ctx,"fixture/reviewer")(request,[],signal),{kind:"handoff",failureCode:"invalid_tool"});
});

for (const [kind,factory] of [["reviewer",createNativeRegistryBridge],["builder",createNativeBuilderRegistryBridge]]) test(`native ${kind} bridge refuses selected compatibility endpoint or backend identity drift before another request`,async()=>{
    const approved={provider:"compat-fixture",id:"fixture/GLM-5.3-Flash",api:"anthropic-messages",baseUrl:"http://127.0.0.1:12345/v1"};
    const requestCompat={...request,route:approved.provider+"/"+approved.id,...(kind==="builder"?{roleId:"native-builder",outputs:["result.txt"]}:{})};
    const completed={provider:approved.provider,model:approved.id,stopReason:"stop",content:[{type:"text",text:"done"}]};
    const fixture=context(completed);
    let current=approved;
    fixture.ctx.modelRegistry.find=()=>current;
    const bridge=factory(fixture.ctx,requestCompat.route,approved);
    assert.equal((await bridge(requestCompat,[],signal)).kind,"completed");
    assert.equal(fixture.calls.length,1);
    assert.equal(typeof fixture.calls[0].options.fetch,"function");
    current={...approved,baseUrl:"http://127.0.0.1:12346/v1"};
    assert.deepEqual(await bridge(requestCompat,[],signal),{kind:"handoff",failureCode:"route_unavailable"});
    assert.equal(fixture.calls.length,1);
    current={...approved,api:"openai-completions"};
    assert.deepEqual(await bridge(requestCompat,[],signal),{kind:"handoff",failureCode:"route_unavailable"});
    assert.equal(fixture.calls.length,1);
    current=approved;
    for(const responseModel of ["fallback",""]){
        const wrong=context({...completed,responseModel});
        wrong.ctx.modelRegistry.find=()=>approved;
        assert.deepEqual(await factory(wrong.ctx,requestCompat.route,approved)(requestCompat,[],signal),{kind:"handoff",failureCode:"reported_model_mismatch"});
    }
});

test("SDK exceptions and terminal error details are never propagated",async()=>{
    const fixture=context({provider:"fixture",model:"reviewer",stopReason:"error",errorMessage:"private body"});
    const bridge=createNativeRegistryBridge(fixture.ctx,request.route);
    assert.deepEqual(await bridge(request,[],signal),{kind:"handoff",failureCode:"provider_error"});
    fixture.ctx.modelRegistry.streamSimple=()=>{throw new Error("private token");};
    assert.deepEqual(await bridge(request,[],signal),{kind:"handoff",failureCode:"provider_error"});
});

test("queued cancellation prevents provider invocation, not merely receipt acceptance",async()=>{
    const fixture=context({provider:"fixture",model:"reviewer",stopReason:"stop",content:[{type:"text",text:"late"}]});
    const controller=new AbortController();
    const pending=createNativeRegistryBridge(fixture.ctx,request.route)(request,[],controller.signal);
    controller.abort();
    assert.deepEqual(await pending,{kind:"handoff",failureCode:"provider_error"});
    assert.equal(fixture.calls.length,0);
});

test("Reviewer only offers reading while approved sources remain, then answers without tools",async()=>{
    const approved={...request,sources:[{name:"invoice.py"},{name:"total.txt"}]};
    const toolCall=name=>({provider:"fixture",model:"reviewer",stopReason:"toolUse",
        content:[{type:"toolCall",name:"read_snapshot",id:"read-next",arguments:{name}}]});
    const history=[{id:"read-1",name:"invoice.py",text:"2400"}];
    for(const [name,kind] of [["invoice.py","handoff"],["not-approved","handoff"],["total.txt","read"]]){
        const f=context(toolCall(name));
        const result=await createNativeRegistryBridge(f.ctx,approved.route)(approved,history,signal);
        assert.equal(result.kind,kind);
        assert.deepEqual(f.calls[0].context.tools.map(t=>t.name),["read_snapshot"]);
    }
    const all=[...history,{id:"read-2",name:"total.txt",text:"2400"}];
    const f=context({provider:"fixture",model:"reviewer",stopReason:"stop",content:[{type:"text",text:"The totals match."}]});
    assert.deepEqual(await createNativeRegistryBridge(f.ctx,approved.route)(approved,all,signal),{kind:"completed",text:"The totals match."});
    assert.deepEqual(f.calls[0].context.tools,[]);
    assert.match(f.calls[0].context.systemPrompt,/without tools/);
    const unexpected=context(toolCall("total.txt"));
    assert.deepEqual(await createNativeRegistryBridge(unexpected.ctx,approved.route)(approved,all,signal),{kind:"handoff",failureCode:"invalid_tool"});
});
