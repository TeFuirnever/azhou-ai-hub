import assert from "node:assert/strict";
import {test} from "node:test";
import {createNativeRegistryBridge,createNativeBuilderRegistryBridge,createNativeExplainerRegistryBridge} from "../plugins/pi/native-registry-bridge.ts";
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

test("native explainer receives distinct immutable role policy and exact verified source citations",async()=>{
    const approved={...request,roleId:"native-explainer",brief:"How does reserve work?"};
    const history=[{id:"read-1",name:"invoice.py",text:"stock=5\nstock-=2"}];
    const answer={explanation:"The operation subtracts two from stock.",citations:[{name:"invoice.py",line:2,quote:"stock-=2"}]};
    const f=context({provider:"fixture",model:"reviewer",stopReason:"stop",content:[{type:"text",text:JSON.stringify(answer)}]});
    const bridge=createNativeExplainerRegistryBridge(f.ctx,approved.route,model);
    const reply=await bridge(approved,history,signal);
    assert.equal(reply.kind,"completed");
    assert.match(reply.text,/The operation subtracts two from stock\./);
    assert.match(reply.text,/invoice\.py:2.*stock-=2/);
    assert.match(reply.text,/rationale.*not established/i);
    assert.deepEqual(f.calls[0].context.tools,[]);
    assert.match(f.calls[0].context.systemPrompt,/senior engineer/);
    assert.match(f.calls[0].context.systemPrompt,/approved snapshots/);
    assert.doesNotMatch(f.calls[0].context.systemPrompt,/bounded findings|Identify concrete issues/);
    assert.equal(await bridge(request,history,signal).then(value=>value.kind),"handoff");
    assert.equal(f.calls.length,1);
});

test("explainer accepts exact physical line content regardless of LF or CRLF and rejects forged evidence",async()=>{
    const approved={...request,roleId:"native-explainer"};
    const reply={provider:"fixture",model:"reviewer",stopReason:"stop"};
    const answer={explanation:"The operation subtracts two.",citations:[{name:"invoice.py",line:2,quote:"stock-=2"}]};
    const completed=value=>context({...reply,content:[{type:"text",text:JSON.stringify(value)}]});
    const exact=[{id:"r1",name:"invoice.py",text:"stock=5\r\nstock-=2\r\n"}];
    let f=completed(answer);
    assert.equal((await createNativeExplainerRegistryBridge(f.ctx,approved.route)(approved,exact,signal)).kind,"completed");
    for(const value of [
        {...answer,citations:[{...answer.citations[0],line:1}]},
        {...answer,citations:[{...answer.citations[0],name:"foreign.py"}]},
        {...answer,citations:[{...answer.citations[0],quote:"stock-=3"}]},
        {...answer,citations:[...answer.citations,...answer.citations]},
        {...answer,citations:[]},
        {...answer,citations:[{...answer.citations[0],line:2.5}]},
        {...answer,explanation:"hidden\u202ereversed"},
        {...answer,reason:"invented rationale"},
        {...answer,explanation:"   "},
    ]) {
        f=completed(value);
        assert.deepEqual(await createNativeExplainerRegistryBridge(f.ctx,approved.route)(approved,exact,signal),{kind:"handoff",failureCode:"invalid_response"});
    }
    const malformed=context({...reply,content:[{type:"text",text:"\x60\x60\x60json "+JSON.stringify(answer)+"\x60\x60\x60"}]});
    assert.deepEqual(await createNativeExplainerRegistryBridge(malformed.ctx,approved.route)(approved,exact,signal),{kind:"handoff",failureCode:"invalid_response"});
    f=completed(answer);
    assert.deepEqual(await createNativeExplainerRegistryBridge(f.ctx,approved.route)(approved,[],signal),{kind:"handoff",failureCode:"incomplete_evidence"});
    const tool=context({...reply,stopReason:"toolUse",content:[{type:"toolCall",id:"r2",name:"write_artifact",arguments:{name:"out",text:"bad"}}]});
    assert.deepEqual(await createNativeExplainerRegistryBridge(tool.ctx,approved.route)(approved,exact,signal),{kind:"handoff",failureCode:"invalid_tool_name"});
    assert.deepEqual(tool.calls[0].context.tools,[]);
});

test("explainer first read requires exactly one call and distinguishes bounded invalid shapes",async()=>{
    const approved={...request,roleId:"native-explainer",sources:[{name:"invoice.py"},{name:"total.txt"}]};
    const first={type:"toolCall",name:"read_snapshot",id:"read-1",arguments:{name:"invoice.py"}};
    const second={...first,id:"read-2",arguments:{name:"total.txt"}};
    for(const [stopReason,content,failureCode] of [
        ["toolUse",[first,second],"invalid_tool_count"],
        ["toolUse",[],"invalid_tool_count"],
        ["toolUse",[{...first,name:"private-provider-tool"}],"invalid_tool_name"],
        ["toolUse",[{...first,arguments:{name:"invoice.py",secret:"private-value"}}],"invalid_tool_arguments"],
        ["toolUse",[{...first,arguments:{names:["invoice.py","total.txt"]}}],"invalid_tool_arguments"],
        ["toolUse",[{...first,arguments:{name:"private-path"}}],"invalid_tool_source"],
        ["toolUse",[{...first,id:"private/path"}],"invalid_tool_id"],
        ["stop",[first],"invalid_tool_stop_reason"],
    ]) {
        const f=context({provider:"fixture",model:"reviewer",stopReason,content});
        const result=await createNativeExplainerRegistryBridge(f.ctx,approved.route)(approved,[],signal);
        assert.deepEqual(result,{kind:"handoff",failureCode});
        assert.equal(f.calls.length,1);
        assert.doesNotMatch(JSON.stringify(result),/private-(?:provider|value|path)|private\/path/);
    }
});

test("explainer explicitly requests one unread snapshot per response then tool-free final",async()=>{
    const approved={...request,roleId:"native-explainer",sources:[{name:"invoice.py"},{name:"total.txt"}]};
    const first={type:"toolCall",name:"read_snapshot",id:"read-1",arguments:{name:"invoice.py"}};
    const second={...first,id:"read-2",arguments:{name:"total.txt"}};
    const read1={id:"read-1",name:"invoice.py",text:"subtotal=2400"};
    const read2={id:"read-2",name:"total.txt",text:"total=2400"};
    const result=content=>context({provider:"fixture",model:"reviewer",stopReason:"toolUse",content});
    for(const [call,history,want] of [[first,[],read1],[second,[read1],read2]]) {
        const f=result([call]);
        assert.deepEqual(await createNativeExplainerRegistryBridge(f.ctx,approved.route)(approved,history,signal),
            {kind:"read",id:want.id,name:want.name});
        assert.match(f.calls[0].context.systemPrompt,/exactly one read_snapshot call per response/);
        assert.match(f.calls[0].context.systemPrompt,/never batch/i);
        assert.match(f.calls[0].context.systemPrompt,/exactly one key, name/);
        assert.match(f.calls[0].context.systemPrompt,/For the final tool-free answer, return only JSON/);
        assert.deepEqual(f.calls[0].context.tools.map(t=>t.name),["read_snapshot"]);
    }
    const duplicate=result([{...second,id:read1.id}]);
    assert.deepEqual(await createNativeExplainerRegistryBridge(duplicate.ctx,approved.route)(approved,[read1],signal),{kind:"handoff",failureCode:"invalid_tool_id"});
    const already=result([first]);
    assert.deepEqual(await createNativeExplainerRegistryBridge(already.ctx,approved.route)(approved,[read1],signal),{kind:"handoff",failureCode:"invalid_tool_source"});
    const f=context({provider:"fixture",model:"reviewer",stopReason:"stop",content:[{type:"text",text:JSON.stringify({
        explanation:"The totals agree.",citations:[{name:read1.name,line:1,quote:read1.text},{name:read2.name,line:1,quote:read2.text}]})}]});
    const completed=await createNativeExplainerRegistryBridge(f.ctx,approved.route)(approved,[read1,read2],signal);
    assert.equal(completed.kind,"completed");
    assert.deepEqual(f.calls[0].context.tools,[]);
});
