import { createHash } from "node:crypto";
import { constants, closeSync, fstatSync, lstatSync, mkdirSync, openSync, readSync, readlinkSync, readdirSync, realpathSync, symlinkSync, writeFileSync } from "node:fs";
import { lstat, mkdir, open, realpath } from "node:fs/promises";
import { basename, dirname, isAbsolute, join, relative, resolve, sep } from "node:path";

const MAX_FILES=20_000;
const MAX_BYTES=256*1024*1024;
const MAX_FILE_BYTES=32*1024*1024;
const MAX_DEPTH=32;
const forbidden=/^(?:\.env(?:\..*)?|\.npmrc|\.git|auth\.json|credentials\.json|token\.json)$/i;
const inside=(root:string,path:string)=>path===root||path.startsWith(root+sep);
type Entry=[string,"directory"]|[string,"file",boolean,string]|[string,"link",string];

async function inventory(root:string,destination?:string,signal?:AbortSignal):Promise<string> {
    const entries:Entry[]=[];
    let total=0;
    async function walk(path:string,depth:number):Promise<void>{
        if(entries.length%64===0) await new Promise<void>(resolve=>setImmediate(resolve));
        signal?.throwIfAborted();
        if(depth>MAX_DEPTH || entries.length>=MAX_FILES) throw new Error("runtime inventory limit");
        const name=relative(root,path).split(sep).join("/");
        if(name && name.split("/").some(part=>forbidden.test(part))) throw new Error("unexpected private runtime path");
        const stat=lstatSync(path);
        if(stat.isSymbolicLink()){
            const target=readlinkSync(path);
            if(isAbsolute(target)||!inside(root,resolve(dirname(path),target))||
                !inside(root,realpathSync(path)) || !(lstatSync(realpathSync(path))).isFile())
                throw new Error("runtime link escapes package");
            entries.push([name,"link",target]);
            if(destination) symlinkSync(target,join(destination,name));
            return;
        }
        if(stat.isDirectory()){
            if(!inside(root,realpathSync(path))) throw new Error("runtime directory escapes package");
            if(name) entries.push([name,"directory"]);
            if(destination && name) mkdirSync(join(destination,name),{mode:0o700});
            for(const child of readdirSync(path).sort()) await walk(join(path,child),depth+1);
            return;
        }
        if(!stat.isFile()||stat.nlink!==1||stat.size>MAX_FILE_BYTES||
            !inside(root,realpathSync(path))) throw new Error("unsupported runtime file");
        total+=stat.size;
        if(total>MAX_BYTES) throw new Error("runtime byte limit");
        const handle=openSync(path,constants.O_RDONLY|constants.O_NOFOLLOW|constants.O_NONBLOCK);
        try {
            const before=fstatSync(handle);
            if(!before.isFile()||before.nlink!==1||before.dev!==stat.dev||before.ino!==stat.ino||before.size!==stat.size)
                throw new Error("runtime changed");
            const bytes=Buffer.alloc(stat.size+1);
            let count=0;
            for(;;){
                const bytesRead=readSync(handle,bytes,count,bytes.length-count,count);
                if(!bytesRead)break;
                count+=bytesRead;
                if(count>stat.size)throw new Error("runtime grew");
            }
            const after=fstatSync(handle);
            if(count!==stat.size||after.size!==stat.size||after.mtimeMs!==stat.mtimeMs)throw new Error("runtime changed");
            const content=bytes.subarray(0,count);
            const executable=Boolean(stat.mode&0o111);
            entries.push([name,"file",executable,createHash("sha256").update(content).digest("hex")]);
            if(destination) writeFileSync(join(destination,name),content,{mode:executable?0o700:0o600,flag:"wx"});
        } finally {closeSync(handle);}
    }
    await walk(root,0);
    return createHash("sha256").update(JSON.stringify(entries)).digest("hex");
}

async function packageRoot(piPath:string):Promise<string>{
    const pi=await realpath(piPath);
    const root=resolve(dirname(pi),"../..");
    if(basename(root)!=="pi-coding-agent" || basename(dirname(root))!=="@earendil-works" ||
        basename(dirname(dirname(root)))!=="node_modules") throw new Error("not an installed Pi package");
    const manifest=join(root,"package.json");
    const stat=await lstat(manifest);
    if(pi!==join(root,"dist/bundle/cli.js") || !stat.isFile() || stat.nlink!==1 || stat.size>32_768)
        throw new Error("not a native Pi package");
    const file=await open(manifest,constants.O_RDONLY|constants.O_NOFOLLOW|constants.O_NONBLOCK);
    try {
        const before=await file.stat();
        if(!before.isFile() || before.nlink!==1 || before.dev!==stat.dev || before.ino!==stat.ino || before.size!==stat.size)
            throw new Error("runtime manifest changed");
        const buffer=Buffer.alloc(stat.size+1);
        let count=0;
        for(;;){
            const {bytesRead}=await file.read(buffer,count,buffer.length-count,count);
            if(!bytesRead)break;
            count+=bytesRead;
            if(count>stat.size)throw new Error("runtime manifest grew");
        }
        if(count!==stat.size || JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(buffer.subarray(0,count))).name!=="@earendil-works/pi-coding-agent")
            throw new Error("not a native Pi package");
    } finally {await file.close();}
    return root;
}

export async function nativeRuntimeDigest(piPath:string):Promise<string>{
    return inventory(await packageRoot(piPath));
}

export async function copyPinnedNativeRuntime(piPath:string,destination:string,expected:string,signal?:AbortSignal):Promise<string|undefined>{
    if(!/^[a-f0-9]{64}$/.test(expected))return undefined;
    const root=await packageRoot(piPath);
    await mkdir(destination,{mode:0o700});
    const copy=await realpath(destination);
    if(await inventory(root,copy,signal)!==expected)return undefined;
    if(await inventory(copy,undefined,signal)!==expected)return undefined;
    return join(copy,"dist/bundle/cli.js");
}
