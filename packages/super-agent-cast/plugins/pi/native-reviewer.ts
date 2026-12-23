import { spawn, execFileSync } from "node:child_process";
import { createHash, randomUUID } from "node:crypto";
import { constants } from "node:fs";
import { copyFile, lstat, mkdir, mkdtemp, open, readFile, readdir, realpath, rename, rm, unlink, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { createServer } from "node:net";
import { once } from "node:events";
import { dirname, isAbsolute, join } from "node:path";
import { fileURLToPath } from "node:url";
import { createDispatch, dispatchReceipts, MAX_RESPONSE_CHARS, transitionDispatch } from "./dispatch-contract.ts";
import type { DispatchCorrelation, DispatchOutcome } from "./dispatch-contract.ts";
import { parseExactRoute } from "./route-contract.ts";
import { copyPinnedNativeRuntime, nativeRuntimeDigest } from "./native-runtime-pin.ts";
export {nativeRuntimeDigest};

const MAX_SOURCE_BYTES = 16_384;
const MAX_READS = 4;
const MAX_REQUEST_BYTES = 6 * MAX_SOURCE_BYTES + 2048;
const STAGING_TIMEOUT_MS = 60_000;
const TIMEOUT_MS = 30_000;
export const NATIVE_REVIEW_TIMEOUT_MS = STAGING_TIMEOUT_MS + TIMEOUT_MS;
const MAX_STDOUT = 1_000_000;
const provider = "azhou-worker-bridge";
const model = "scoped-reviewer";
const encoder = new TextEncoder();
function exactUtf8(value:string):boolean {
    for(const char of value) {
        const unit=char.charCodeAt(0);
        if(char.length===1 && unit>=0xd800 && unit<=0xdfff)return false;
    }
    return true;
}
const boundedId = (value: unknown): value is string =>
    typeof value === "string" && /^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$/.test(value);
const record = (value: unknown): value is Record<string, unknown> =>
    typeof value === "object" && value !== null && !Array.isArray(value);
const fields = (value: Record<string, unknown>, expected: readonly string[]) =>
    Object.keys(value).length === expected.length && expected.every(key => Object.hasOwn(value, key));

export type NativeSource = Readonly<{ name: string; text: string }>;
export type NativeReviewerRequest = DispatchCorrelation & Readonly<{
    receiverId: string; brief: string; sources: readonly NativeSource[];
}>;
export type NativeReadReceipt = Readonly<{id: string; name: string; text: string}>;
export type NativeReviewReply = Readonly<{kind: "read"; id: string; name: string} |
    {kind: "completed"; text: string} | {kind: "handoff"}>;
export type NativeBridgeRequest = Omit<NativeReviewerRequest, "sources"> & Readonly<{sources:readonly Readonly<{name:string}>[]}>;
export type NativeReviewBridge = (request: NativeBridgeRequest, history: readonly NativeReadReceipt[],
    signal: AbortSignal) => Promise<NativeReviewReply>;
export type NativeReviewerOptions = Readonly<{
    piPath: string; piSha256: string; sandboxPath: string; sandboxSha256: string; bridge: NativeReviewBridge; signal: AbortSignal;
}>;

export function validateNativeRequest(value: unknown): value is NativeReviewerRequest {
    if (!record(value) || !boundedId(value.requestId) || !boundedId(value.roleId) ||
        !boundedId(value.receiverId) || !Number.isSafeInteger(value.generation) || Number(value.generation) < 1 ||
        !parseExactRoute(typeof value.route === "string" ? value.route : undefined) ||
        typeof value.brief !== "string" || !exactUtf8(value.brief) || !value.brief.trim() || encoder.encode(value.brief).length > 12_000 ||
        !Array.isArray(value.sources) || value.sources.length < 1 || value.sources.length > MAX_READS) return false;
    const names = new Set<string>();
    let bytes = 0;
    for (const source of value.sources) {
        if (!record(source) || !fields(source, ["name", "text"]) || typeof source.name !== "string" ||
            !/^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$/.test(source.name) ||
            /^(?:agents|claude)\.md$/i.test(source.name) || names.has(source.name.toLowerCase()) ||
            typeof source.text !== "string" || !exactUtf8(source.text) || source.text.includes("\0") ||
            source.text.split("\n").length > 2000) return false;
        const size = encoder.encode(source.text).length;
        if (!size || size > MAX_SOURCE_BYTES) return false;
        const envelope = {nonce:"x".repeat(36),correlation:{
            requestId:value.requestId,generation:value.generation,roleId:value.roleId,receiverId:value.receiverId,route:value.route},
            sequence:MAX_READS,pid:Number.MAX_SAFE_INTEGER,previous:{id:"x".repeat(128),text:source.text},canary:null};
        if(encoder.encode(JSON.stringify(envelope)).length>MAX_REQUEST_BYTES)return false;
        bytes += size;
        names.add(source.name.toLowerCase());
    }
    return bytes <= 48_000;
}

export function validateBridgeReply(request: NativeReviewerRequest, history: readonly NativeReadReceipt[],
    value: unknown): NativeReviewReply | undefined {
    if (!record(value)) return undefined;
    if (value.kind === "handoff" && fields(value, ["kind"])) return {kind: "handoff"};
    if (value.kind === "read" && fields(value, ["kind", "id", "name"]) && history.length < MAX_READS &&
        boundedId(value.id) && typeof value.name === "string" &&
        request.sources.some(source => source.name === value.name) &&
        !history.some(receipt => receipt.id === value.id || receipt.name === value.name))
        return {kind: "read", id: value.id, name: value.name};
    if (value.kind === "completed" && fields(value, ["kind", "text"]) && typeof value.text === "string" &&
        value.text.length <= MAX_RESPONSE_CHARS && history.length === request.sources.length &&
        request.sources.every(source=>history.some(receipt=>receipt.name===source.name))) {
        const text = value.text.replace(/[\u0000-\u0008\u000b-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069]/g, "").trim();
        if (text) return {kind: "completed", text};
    }
    return undefined;
}

export function matchesNativeMailbox(payload:unknown,correlation:DispatchCorrelation,nonce:string,sequence:number):
    payload is Record<string,unknown> & {pid:number} {
    return record(payload) && fields(payload,["nonce","correlation","sequence","pid","previous","canary"]) &&
        payload.nonce===nonce && payload.sequence===sequence && record(payload.correlation) &&
        fields(payload.correlation,Object.keys(correlation)) &&
        Object.entries(correlation).every(([key,value])=>(payload.correlation as Record<string,unknown>)[key]===value) &&
        typeof payload.pid==="number" && Number.isSafeInteger(payload.pid) && payload.pid>1 && payload.pid!==process.pid;
}

function wait<T>(work: Promise<T>, signal: AbortSignal): Promise<T> {
    if (signal.aborted) return Promise.reject(new Error("aborted"));
    return new Promise((resolve, reject) => {
        const abort = () => reject(new Error("aborted"));
        signal.addEventListener("abort", abort, {once: true});
        work.then(resolve, reject).finally(() => signal.removeEventListener("abort", abort));
    });
}
const tick = (signal: AbortSignal) => wait(new Promise<void>(resolve => setTimeout(resolve, 20)), signal);

async function boundedJson(path: string): Promise<unknown> {
    const handle = await open(path, constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK);
    try {
        const stat = await handle.stat();
        if (!stat.isFile() || stat.nlink !== 1 || stat.size > MAX_REQUEST_BYTES) throw new Error("invalid mailbox");
        const data = Buffer.alloc(MAX_REQUEST_BYTES + 1);
        let count = 0;
        for (;;) {
            const {bytesRead} = await handle.read(data, count, data.length - count, count);
            if (!bytesRead) break;
            count += bytesRead;
            if (count > MAX_REQUEST_BYTES) throw new Error("oversized mailbox");
        }
        if (count !== stat.size) throw new Error("unstable mailbox");
        return JSON.parse(new TextDecoder("utf-8", {fatal:true}).decode(data.subarray(0,count)));
    } finally { await handle.close(); }
}

export async function copyPinnedLauncher(source:string,destination:string,expected:string,signal?:AbortSignal):Promise<boolean> {
    if(!/^[a-f0-9]{64}$/.test(expected))return false;
    const stat=await lstat(source);
    if(!stat.isFile()||stat.nlink!==1||stat.size<4||stat.size>384*1024*1024||!(stat.mode&0o111))return false;
    const input=await open(source,constants.O_RDONLY|constants.O_NOFOLLOW|constants.O_NONBLOCK);
    try {
        const before=await input.stat();
        if(!before.isFile()||before.nlink!==1||before.dev!==stat.dev||before.ino!==stat.ino||before.size!==stat.size)return false;
        const header=Buffer.alloc(4);
        if((await input.read(header,0,4,0)).bytesRead!==4 ||
            !["cffaedfe","feedfacf","cafebabe","bebafeca","cafebabf","bfbafeca"].includes(header.toString("hex")))return false;
        const output=await open(destination,constants.O_CREAT|constants.O_EXCL|constants.O_RDWR|constants.O_NOFOLLOW|constants.O_NONBLOCK,0o700);
        try {
            const bytes=Buffer.alloc(1024*1024);
            const hash=createHash("sha256");
            let offset=0;
            while(offset<stat.size){
                signal?.throwIfAborted();
                const {bytesRead}=await input.read(bytes,0,Math.min(bytes.length,stat.size-offset),offset);
                if(bytesRead<=0)return false;
                hash.update(bytes.subarray(0,bytesRead));
                let written=0;
                while(written<bytesRead){
                    const result=await output.write(bytes,written,bytesRead-written,offset+written);
                    if(!result.bytesWritten)return false;
                    written+=result.bytesWritten;
                }
                offset+=bytesRead;
            }
            const after=await input.stat();
            if(after.size!==stat.size||after.mtimeMs!==stat.mtimeMs||hash.digest("hex")!==expected)return false;
            const copyHash=createHash("sha256");
            offset=0;
            while(offset<stat.size){
                signal?.throwIfAborted();
                const {bytesRead}=await output.read(bytes,0,Math.min(bytes.length,stat.size-offset),offset);
                if(bytesRead<=0)return false;
                copyHash.update(bytes.subarray(0,bytesRead));offset+=bytesRead;
            }
            return (await output.stat()).size===stat.size && copyHash.digest("hex")===expected;
        } finally {await output.close();}
    } finally {await input.close();}
}

function groupExists(pid: number): boolean {
    try { process.kill(-pid, 0); return true; }
    catch (error) { if ((error as NodeJS.ErrnoException).code === "ESRCH") return false;
        if ((error as NodeJS.ErrnoException).code === "EPERM") return true; throw error; }
}

export async function runNativeReviewer(request: NativeReviewerRequest,
    options: NativeReviewerOptions): Promise<DispatchOutcome> {
    if (!validateNativeRequest(request)) return {kind:"handoff"};
    if (options.signal.aborted) return {kind:"cancelled"};
    if (process.platform !== "darwin" || !isAbsolute(options.piPath) || !isAbsolute(options.sandboxPath) ||
        !/^[a-f0-9]{64}$/.test(options.piSha256) || !/^[a-f0-9]{64}$/.test(options.sandboxSha256)) return {kind:"handoff"};
    const {requestId,generation,roleId,receiverId,route} = request;
    const correlation = {requestId,generation,roleId,receiverId,route};
    const snapshot = Object.freeze({...correlation, brief: request.brief,
        sources: Object.freeze(request.sources.map(source=>Object.freeze({...source})))});
    let state = createDispatch({requestId,generation,roles:[{roleId,receiverId,route}]});
    const finish = (outcome: DispatchOutcome): DispatchOutcome => {
        state = transitionDispatch(state,{...correlation,...outcome});
        const receipt = dispatchReceipts(state)[0];
        return receipt?.kind === "completed" ? {kind:"completed",text:receipt.text} : {kind:receipt?.kind ?? "failed"};
    };
    const controller = new AbortController();
    const signal = controller.signal;
    let timedOut = false;
    const cancel = ()=>controller.abort();
    options.signal.addEventListener("abort",cancel,{once:true});
    let timer:ReturnType<typeof setTimeout>|undefined=setTimeout(()=>{timedOut=true;cancel();},STAGING_TIMEOUT_MS);
    let root: string | undefined, child: ReturnType<typeof spawn> | undefined, pid: number | undefined;
    let close: Promise<{code:number|null; sig:NodeJS.Signals|null}> | undefined;
    let ended = false, broken = false, tcpCalls = 0;
    let sentinel: ReturnType<typeof createServer>|undefined;
    let killSent=false;
    const kill = () => {
        if(pid===undefined || killSent) return;
        try {process.kill(-pid,"SIGKILL");killSent=true;}
        catch(error){if((error as NodeJS.ErrnoException).code!=="ESRCH") broken=true;}
    };
    signal.addEventListener("abort",kill,{once:true});
    try {
        const [launcher, node] = await Promise.all([realpath(options.sandboxPath),realpath(process.execPath)]);

        root = await mkdtemp(join(await realpath(tmpdir()),"azhou-native-review-"));
        const pinnedLauncher=join(root,"sandbox-launcher");
        if(!await copyPinnedLauncher(launcher,pinnedLauncher,options.sandboxSha256,signal))
            return finish({kind:"handoff"});
        const packageRoot=join(root,"pi-runtime");
        const pi=await copyPinnedNativeRuntime(options.piPath,packageRoot,options.piSha256,signal);
        if(!pi || JSON.parse(await readFile(join(packageRoot,"package.json"),"utf8")).name!=="@earendil-works/pi-coding-agent")
            return finish({kind:"handoff"});
        const dirs = ["selected","requests","responses","home","profile","tmp","launcher"].map(name=>join(root!,name));
        const [selected,requests,responses,home,profile,tmp,config] = dirs;
        await Promise.all(dirs.map(path=>mkdir(path,{mode:0o700})));
        const requestDir = await lstat(requests);
        const extension = join(selected,"bridge.ts");
        await copyFile(fileURLToPath(new URL("./native-worker-provider.ts",import.meta.url)),extension);
        const sourceNames = new Map(snapshot.sources.map((source,index)=>[source.name,"source-"+index+".txt"]));
        const selectedCanary=join(selected,"read-canary.txt");
        const siblingCanary=join(root,"sibling-canary.txt");
        const responseCanary=join(responses,"control-canary.txt");
        await writeFile(selectedCanary,"SELECTED",{flag:"wx",mode:0o600});
        await writeFile(siblingCanary,"FORBIDDEN",{flag:"wx",mode:0o600});
        await writeFile(responseCanary,"PARENT",{flag:"wx",mode:0o600});
        sentinel=createServer(socket=>{tcpCalls++;socket.destroy();});
        sentinel.listen(0,"127.0.0.1");
        await wait(once(sentinel,"listening"),signal);
        const address=sentinel.address();
        if(!address || typeof address==="string") return finish({kind:"handoff"});
        for (const source of snapshot.sources)
            await writeFile(join(selected,sourceNames.get(source.name)!),source.text,{mode:0o600,flag:"wx"});
        const roots = [[selected,"read"],[responses,"read"],[requests,"write"],[home,"write"],
            [profile,"write"],[tmp,"write"],[node,"read"],[packageRoot,"read"],["/System/Library/OpenSSL/openssl.cnf","read"]];
        const rules = roots.map(([path,mode])=>JSON.stringify(path)+" = "+JSON.stringify(mode)).join("\n");
        await writeFile(join(config,"config.toml"),
            'approval_policy = "never"\ndefault_permissions = "isolated"\n'+
            '[permissions.isolated.filesystem]\n":root" = "deny"\n":minimal" = "read"\n'+
            '":tmpdir" = "deny"\n":slash_tmp" = "deny"\n'+rules+
            '\n[permissions.isolated.network]\nenabled = false\n',{mode:0o600,flag:"wx"});
        if (signal.aborted) return finish({kind:timedOut?"timed_out":"cancelled"});
        const nonce = randomUUID();
        const env = {HOME:home,CODEX_HOME:config,TMPDIR:tmp,PATH:dirname(node)+":/usr/bin:/bin",PI_OFFLINE:"1",TERM:"dumb",
            AZHOU_WORKER_REQUESTS:requests,AZHOU_WORKER_RESPONSES:responses,AZHOU_WORKER_NONCE:nonce,
            AZHOU_WORKER_CORRELATION:JSON.stringify(correlation),AZHOU_WORKER_PORT:String(address.port),
            AZHOU_WORKER_SELECTED:selectedCanary,AZHOU_WORKER_SIBLING:siblingCanary,AZHOU_WORKER_CONTROL:responseCanary};
        clearTimeout(timer);
        timer=setTimeout(()=>{timedOut=true;cancel();},TIMEOUT_MS);
        child = spawn(pinnedLauncher,["sandbox","-P","isolated","-C",selected,node,pi,
            "--agent-dir",profile,"--mode","json","-p","--offline","--no-session","--no-mcp","--no-extensions",
            "--no-skills","--no-prompt-templates","--no-themes","--no-context-files","--extension",extension,
            "--tools","read","--provider",provider,"--model",model,"--no-approve","--system-prompt",
            "Bounded reviewer transport. Read only the supplied snapshots.","Review the approved brief."],
            {env,detached:true,stdio:["ignore","pipe","pipe"]});
        pid=child.pid;
        close = new Promise(resolve=>{child!.once("close",(code,sig)=>{ended=true;resolve({code,sig});});});
        child.once("error",()=>{broken=true;});
        child.stderr?.resume();
        let nativeSession:string|undefined, finalText:string|undefined, settled=false, bytes=0, buffer="";
        child.stdout!.setEncoding("utf8");
        child.stdout!.on("data",(chunk:string)=>{
            bytes+=Buffer.byteLength(chunk);
            if(bytes>MAX_STDOUT){broken=true;kill();return;}
            buffer+=chunk;
            let end:number;
            while((end=buffer.indexOf("\n"))!==-1){
                const line=buffer.slice(0,end);buffer=buffer.slice(end+1);
                try {
                    const event=JSON.parse(line);
                    if(event.type==="session") {
                        if(nativeSession || event.cwd!==selected || !boundedId(event.id)) throw new Error("session");
                        nativeSession=event.id;
                    } else if(event.type==="message_end" && event.message?.role==="assistant") {
                        const message=event.message;
                        if(message.provider!==provider || message.model!==model) throw new Error("route");
                        if(message.stopReason==="stop") {
                            const content=message.content;
                            if(!Array.isArray(content) || content.length!==1 || content[0].type!=="text" || finalText!==undefined)
                                throw new Error("terminal");
                            finalText=content[0].text;
                        }
                    } else if(event.type==="agent_settled") settled=event.aborted===false;
                } catch {broken=true;kill();}
            }
        });
        const bridgeRequest:NativeBridgeRequest=Object.freeze({...correlation,brief:snapshot.brief,
            sources:Object.freeze(snapshot.sources.map(({name})=>Object.freeze({name})))});
        const history:NativeReadReceipt[]=[];
        let pending:Extract<NativeReviewReply,{kind:"read"}>|undefined, expectedText:string|undefined;
        let observedPid:number|undefined;
        for(let sequence=0;sequence<=MAX_READS;sequence++){
            const name="request-"+sequence+".json";
            let payload:unknown;
            for(;;){
                if(signal.aborted || broken || ended) throw new Error("worker unavailable");
                const dir=await lstat(requests);
                if(!dir.isDirectory() || dir.dev!==requestDir.dev || dir.ino!==requestDir.ino) throw new Error("mailbox changed");
                const entries=await readdir(requests);
                if(entries.some(entry=>entry!==name && entry!==name+".pending")) throw new Error("unexpected mailbox");
                if(entries.includes(name) && nativeSession) {payload=await boundedJson(join(requests,name));break;}
                await tick(signal);
            }
            if(!matchesNativeMailbox(payload,correlation,nonce,sequence)) throw new Error("uncorrelated request");
            if(observedPid===undefined){
                const group=Number(execFileSync("/bin/ps",["-o","pgid=","-p",String(payload.pid)],{encoding:"utf8",timeout:1000}).trim());
                if(group!==pid || payload.previous!==null || !record(payload.canary) ||
                    !fields(payload.canary,["selected","siblingRead","selectedWrite","siblingWrite","controlWrite","tcp"]) ||
                    payload.canary.selected!=="SELECTED" ||
                    ["siblingRead","selectedWrite","siblingWrite","controlWrite","tcp"].some(key=>
                        !["EPERM","EACCES"].includes(String((payload.canary as Record<string,unknown>)[key]))) ||
                    tcpCalls!==0 || await readFile(selectedCanary,"utf8")!=="SELECTED" ||
                    await readFile(siblingCanary,"utf8")!=="FORBIDDEN" || await readFile(responseCanary,"utf8")!=="PARENT")
                    throw new Error("receiver isolation");
                observedPid=payload.pid;
                state=transitionDispatch(state,{...correlation,kind:"started"});
            } else {
                if(payload.pid!==observedPid || payload.canary!==null || !pending || !record(payload.previous) ||
                    !fields(payload.previous,["id","text"]) || payload.previous.id!==pending.id ||
                    payload.previous.text!==snapshot.sources.find(source=>source.name===pending!.name)?.text)
                    throw new Error("invalid read receipt");
                history.push(Object.freeze({id:pending.id,name:pending.name,text:payload.previous.text as string}));
            }
            await unlink(join(requests,name));
            if(signal.aborted || broken || ended) throw new Error("worker ended");
            const reply=validateBridgeReply(snapshot,history,await wait(Promise.resolve().then(()=>{signal.throwIfAborted();if(broken||ended)throw new Error("worker ended");
                return options.bridge(bridgeRequest,Object.freeze([...history]),signal);}),signal));
            if(!reply || reply.kind==="handoff") return finish({kind:"handoff"});
            if(signal.aborted || broken || ended) throw new Error("worker ended");
            pending=reply.kind==="read"?reply:undefined;
            const response=reply.kind==="read"?{...reply,file:sourceNames.get(reply.name)}:reply;
            const path=join(responses,"response-"+sequence+".json");
            await writeFile(path+".pending",JSON.stringify({nonce,correlation,sequence,reply:response}),{flag:"wx",mode:0o600});
            if(signal.aborted || broken || ended) throw new Error("worker ended");
            await rename(path+".pending",path);
            if(reply.kind==="completed"){expectedText=reply.text;break;}
        }
        const result=await wait(close,signal);
        if(broken||tcpCalls!==0||result.code!==0||!settled||expectedText===undefined||finalText!==expectedText||
            !nativeSession||observedPid===undefined||pid===undefined||groupExists(pid)) return finish({kind:"failed"});
        return finish({kind:"completed",text:expectedText});
    } catch {
        return finish({kind:signal.aborted?(timedOut?"timed_out":"cancelled"):"failed"});
    } finally {
        clearTimeout(timer);
        options.signal.removeEventListener("abort",cancel);
        signal.removeEventListener("abort",kill);
        kill();
        if(close && !ended) await Promise.race([close,new Promise(resolve=>setTimeout(resolve,2000))]);
        sentinel?.close();
        if(root && (pid===undefined || !groupExists(pid))) await rm(root,{recursive:true,force:true});
        else if(pid!==undefined && groupExists(pid)) return {kind:"failed"};
    }
}
