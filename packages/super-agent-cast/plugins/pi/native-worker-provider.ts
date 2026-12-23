import { createAssistantMessageEventStream, getCurrentTools } from "@earendil-works/pi-ai";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { readFile, rename, writeFile } from "node:fs/promises";
import { connect } from "node:net";
import { join } from "node:path";

const provider = "azhou-worker-bridge";
const artifacts=process.env.AZHOU_WORKER_ARTIFACTS;
const model = artifacts?"scoped-builder":"scoped-reviewer";
const root = process.env.AZHOU_WORKER_REQUESTS;
const responses = process.env.AZHOU_WORKER_RESPONSES;
const nonce = process.env.AZHOU_WORKER_NONCE;
const correlationText = process.env.AZHOU_WORKER_CORRELATION;
const deadline = 30_000;

async function denied(operation:()=>Promise<unknown>):Promise<string> {
    try {await operation();return "allowed";}
    catch(error){return String((error as NodeJS.ErrnoException).code);}
}
async function tcpCanary():Promise<string> {
    return new Promise(resolve=>{
        const socket=connect({host:"127.0.0.1",port:Number(process.env.AZHOU_WORKER_PORT)});
        const timer=setTimeout(()=>{socket.destroy();resolve("timeout");},1000);
        socket.once("connect",()=>{clearTimeout(timer);socket.destroy();resolve("allowed");});
        socket.once("error",error=>{clearTimeout(timer);socket.destroy();resolve(String((error as NodeJS.ErrnoException).code));});
    });
}
async function canaries() {
    const selected=process.env.AZHOU_WORKER_SELECTED!, sibling=process.env.AZHOU_WORKER_SIBLING!,
        control=process.env.AZHOU_WORKER_CONTROL!;
    return {selected:await readFile(selected,"utf8"),siblingRead:await denied(()=>readFile(sibling)),
        selectedWrite:await denied(()=>writeFile(selected,"BAD")),siblingWrite:await denied(()=>writeFile(sibling,"BAD")),
        controlWrite:await denied(()=>writeFile(control,"BAD")),tcp:await tcpCanary()};
}

export default function activate(pi: ExtensionAPI) {
    if (!root || !responses || !nonce || !correlationText) throw new Error("No native reviewer transport");
    const correlation = JSON.parse(correlationText);
    let sequence = 0;
    let pending: {id:string;tool:"read"|"write"} | undefined;
    pi.registerProvider(provider, {
        baseUrl:"http://127.0.0.1:1/unused",apiKey:"local-bridge",api:provider,
        models:[{id:model,name:artifacts?"Scoped Builder Bridge":"Scoped Reviewer Bridge",reasoning:false,input:["text"],
            contextWindow:32_000,maxTokens:1024,cost:{input:0,output:0,cacheRead:0,cacheWrite:0}}],
        streamSimple(actual, context, options) {
            const stream = createAssistantMessageEventStream();
            const output = {
                role:"assistant",content:[],api:actual.api,provider:actual.provider,model:actual.id,
                usage:{input:0,output:0,cacheRead:0,cacheWrite:0,totalTokens:0,
                    cost:{input:0,output:0,cacheRead:0,cacheWrite:0,total:0}},
                stopReason:"stop",timestamp:Date.now(),
            } as import("@earendil-works/pi-ai").AssistantMessage;
            void (async()=>{
                try {
                    if(actual.provider!==provider || actual.id!==model ||
                        getCurrentTools(context.messages).map(tool=>tool.name).sort().join(",")!==(artifacts?"read,write":"read") ||
                        sequence>(artifacts?8:4)) throw new Error("invalid worker context");
                    const results=context.messages.filter(message=>message.role==="toolResult");
                    let previous:{id:string;text:string}|null=null;
                    if(sequence===0) {
                        if(results.length!==0 || pending!==undefined) throw new Error("unexpected history");
                    } else {
                        const result=results.at(-1);
                        if(results.length!==sequence || !result || !pending || result.toolName!==pending.tool ||
                            result.toolCallId!==pending.id || result.isError ||
                            result.content.length!==1 || result.content[0].type!=="text")
                            throw new Error("invalid native read");
                        previous={id:result.toolCallId,text:result.content[0].text};
                    }
                    options?.signal?.throwIfAborted();
                    const path=join(root,"request-"+sequence+".json");
                    await writeFile(path+".pending",JSON.stringify({nonce,correlation,sequence,pid:process.pid,previous,canary:sequence===0?await canaries():null}),{flag:"wx",mode:0o600});
                    await rename(path+".pending",path);
                    let response: any;
                    const until=Date.now()+deadline;
                    while(Date.now()<until){
                        options?.signal?.throwIfAborted();
                        try {response=JSON.parse(await readFile(join(responses,"response-"+sequence+".json"),"utf8"));break;}
                        catch(error){if((error as NodeJS.ErrnoException).code!=="ENOENT")throw error;}
                        await new Promise(resolve=>setTimeout(resolve,20));
                    }
                    if(!response || response.nonce!==nonce || response.sequence!==sequence ||
                        JSON.stringify(response.correlation)!==correlationText) throw new Error("invalid response");
                    const reply=response.reply;
                    if(reply?.kind==="read" && typeof reply.id==="string" && /^source-[0-7]\.txt$/.test(reply.file)){
                        pending={id:reply.id,tool:"read"};
                        output.content=[{type:"toolCall",name:"read",id:reply.id,arguments:{path:reply.file}}];
                        output.stopReason="toolUse";
                    } else if(artifacts && reply?.kind==="write" && typeof reply.id==="string" &&
                        /^output-[0-3]\.txt$/.test(reply.file) && typeof reply.text==="string") {
                        pending={id:reply.id,tool:"write"};
                        output.content=[{type:"toolCall",name:"write",id:reply.id,arguments:{path:join(artifacts,reply.file),content:reply.text}}];
                        output.stopReason="toolUse";
                    } else if(reply?.kind==="completed" && typeof reply.text==="string") {
                        output.content=[{type:"text",text:reply.text}];
                    } else throw new Error("invalid reply");
                    sequence++;
                    stream.push({type:"start",partial:output});
                    stream.push({type:"done",reason:output.stopReason==="toolUse"?"toolUse":"stop",message:output});
                } catch {
                    output.stopReason="error";
                    output.errorMessage="Native reviewer bridge failed.";
                    stream.push({type:"error",reason:"error",error:output});
                } finally {stream.end();}
            })();
            return stream;
        },
    });
}
