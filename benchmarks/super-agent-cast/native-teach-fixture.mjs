import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {createHash,randomUUID} from "node:crypto";
import {createReadStream} from "node:fs";
import {mkdir,mkdtemp,readFile,readdir,rm,rmdir,writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {isAbsolute,join} from "node:path";
import {pathToFileURL} from "node:url";
import {createDispatch,dispatchReceipts,transitionDispatch} from "../../packages/super-agent-cast/plugins/pi/dispatch-contract.ts";
import {nativeRuntimeDigest,runNativeReviewer} from "../../packages/super-agent-cast/plugins/pi/native-reviewer.ts";
import {createNativeRegistryBridge} from "../../packages/super-agent-cast/plugins/pi/native-registry-bridge.ts";

const [piPath,sandboxPath,...extra]=process.argv.slice(2);
assert.ok(process.platform==="darwin" && piPath && sandboxPath && !extra.length && isAbsolute(piPath) && isAbsolute(sandboxPath));
const sha=value=>createHash("sha256").update(value).digest("hex");
const hash=createHash("sha256");
for await(const chunk of createReadStream(sandboxPath))hash.update(chunk);
const options={piPath,sandboxPath,piSha256:await nativeRuntimeDigest(piPath),sandboxSha256:hash.digest("hex")};
const fixture=await mkdtemp(join(tmpdir(),"azhou-teach-fixture-"));
const project=join(fixture,"repository"), scratch=join(fixture,"scratch");
const priorTmpdir=process.env.TMPDIR;
await mkdir(project); await mkdir(scratch);
process.env.TMPDIR=scratch;
const gitEnv={PATH:"/usr/bin:/bin",HOME:fixture,GIT_CONFIG_NOSYSTEM:"1",GIT_CONFIG_GLOBAL:"/dev/null",
    GIT_AUTHOR_NAME:"Fixture Author",GIT_AUTHOR_EMAIL:"fixture@example.invalid",
    GIT_COMMITTER_NAME:"Fixture Author",GIT_COMMITTER_EMAIL:"fixture@example.invalid",
    GIT_AUTHOR_DATE:"2026-01-01T00:00:00Z",GIT_COMMITTER_DATE:"2026-01-01T00:00:00Z",LC_ALL:"C"};
const git=(...args)=>execFileSync("/usr/bin/git",["-c","core.hooksPath=/dev/null","-C",project,...args],
    {env:gitEnv,encoding:"utf8",stdio:["ignore","pipe","pipe"]});
const initialApi="import {reserve} from './reserve.mjs';\nexport function handle(quantity) {\n    return reserve(quantity);\n}\n";
const sources=[
    {name:"api.mjs",text:"import {reserve} from './reserve.mjs';\nexport function handle(quantity) {\n    if (!Number.isInteger(quantity) || quantity <= 0) return {status:400};\n    return reserve(quantity);\n}\n"},
    {name:"reserve.mjs",text:"import {stock,saveStock} from './store.mjs';\nexport function reserve(quantity) {\n    const balance=stock();\n    if (quantity > balance) return {status:409};\n    saveStock(balance-quantity);\n    return {status:200,balance:stock()};\n}\n"},
    {name:"store.mjs",text:"let balance=5;\nexport function stock() { return balance; }\nexport function saveStock(value) { balance=value; }\n"},
];
const rationales=["single stock owner prevents duplicate balances","reject non-positive/fractional input before touching stock"];
const unknowns=["No PR discussions were supplied.","The record does not establish concurrent reservation safety."];
const sourceClaims=[
    {file:"api.mjs",line:3,claim:"The API rejects non-positive or fractional input before calling reserve."},
    {file:"reserve.mjs",line:4,claim:"The service rejects insufficient stock without saving."},
    {file:"store.mjs",line:1,claim:"The store owns the balance."},
];
const lineText=["    if (!Number.isInteger(quantity) || quantity <= 0) return {status:400};",
    "    if (quantity > balance) return {status:409};","let balance=5;"];
function syntheticReply(role,reads){
    if(role==="how")return {claims:sourceClaims.map((claim,i)=>{
        const source=reads.find(source=>source.name===claim.file);
        const lines=source.text.split("\n"),line=lines.indexOf(lineText[i])+1;
        assert.ok(line>0);
        return {...claim,line,quote:lines[line-1],sourceSha:sha(source.text)};
    })};
    return {recorded:reads.map(source=>{
        const [commit,quote]=source.text.split("\n");
        assert.match(commit,/^[0-9a-f]{40}$/);
        return {commit,quote,historySha:sha(source.text)};
    }),inferences:["Inferred from the code: central ownership alone is not proof of synchronization."],unknowns};
}
let nativeStarted=false,nativeExited=false;
try{
    git("init","-q","--initial-branch=main","--object-format=sha1");
    await Promise.all(sources.map(source=>writeFile(join(project,source.name),source.name==="api.mjs"?initialApi:source.text)));
    git("add","api.mjs","reserve.mjs","store.mjs");
    git("commit","-qm",rationales[0]);
    await writeFile(join(project,"api.mjs"),sources[0].text);
    git("add","api.mjs"); git("commit","-qm",rationales[1]);
    const commits=git("rev-list","--reverse","HEAD").trim().split("\n");
    assert.equal(commits.length,2);
    assert.deepEqual(git("log","--reverse","--format=%H","--","api.mjs").trim().split("\n"),commits);
    assert.deepEqual(git("log","--format=%H","--","store.mjs").trim().split("\n"),[commits[0]]);
    assert.deepEqual(commits.map(commit=>git("show","-s","--format=%s",commit).trim()),rationales);
    assert.equal(git("show",commits[0]+":api.mjs"),initialApi);
    assert.deepEqual(commits.map(commit=>git("diff-tree","--root","--no-commit-id","--name-only","-r",commit).trim().split("\n")),
        [["api.mjs","reserve.mjs","store.mjs"],["api.mjs"]]);
    assert.deepEqual(sources.map(source=>git("show",commits[1]+":"+source.name)),sources.map(source=>source.text));
    const tree=git("rev-parse","HEAD^{tree}").trim();
    const siblingSubject="Validate quantity";
    const [explained,unexplained]=[
        git("commit-tree",tree,"-p",commits[0],"-m",siblingSubject,"-m",rationales[1]).trim(),
        git("commit-tree",tree,"-p",commits[0],"-m",siblingSubject).trim(),
    ];
    assert.notEqual(explained,unexplained);
    const sameCode=commit=>[git("show","-s","--format=%T%n%P%n%s",commit),
        git("diff","--no-ext-diff","--no-textconv",commits[0],commit),
        ...sources.map(source=>git("show",commit+":"+source.name))];
    assert.deepEqual(sameCode(explained),sameCode(unexplained));
    assert.deepEqual(sources.map(source=>git("show",unexplained+":"+source.name)),sources.map(source=>source.text));
    const rationaleFor=commit=>git("show","-s","--format=%b",commit).trim()||null;
    const rationaleMatches=(pinned,record)=>record.commit===pinned && record.quote===rationaleFor(pinned);
    const recorded={commit:explained,quote:rationaleFor(explained)};
    assert.equal(recorded.quote,rationales[1]);
    assert.equal(rationaleFor(unexplained),null);
    assert.ok(rationaleMatches(explained,recorded));
    assert.equal(rationaleMatches(unexplained,recorded),false);
    assert.equal(rationaleMatches(unexplained,{...recorded,commit:unexplained}),false);
    const historical=commits.map((commit,index)=>({name:"commit-"+(index+1)+".txt",
        text:git("show","--no-ext-diff","--no-textconv","--format=%H%n%s","--no-renames",commit)}));
    const facts={how:{claims:sourceClaims.map((claim,index)=>({...claim,quote:lineText[index],sourceSha:sha(sources[index].text)}))},
        why:{recorded:commits.map((commit,index)=>({commit,quote:rationales[index],historySha:sha(historical[index].text)})),
        inferences:["Inferred from the code: central ownership alone is not proof of synchronization."],unknowns}};
    const {handle}=await import(pathToFileURL(join(project,"api.mjs")).href);
    const {stock}=await import(pathToFileURL(join(project,"store.mjs")).href);
    for(const quantity of [0,-1,1.5]){assert.deepEqual(handle(quantity),{status:400});assert.equal(stock(),5);}
    assert.deepEqual(handle(2),{status:200,balance:3});
    assert.deepEqual(handle(6),{status:409});assert.equal(stock(),3);
    const roles=[{roleId:"how",sources,brief:"Explain architecture for a senior engineer from three exact approved source files."},
        {roleId:"why",sources:historical,brief:"Read the recorded commits. Cite recorded author rationale, separate inference and unanswered questions."}];
    const plan={requestId:randomUUID(),generation:1,roles:roles.map(role=>({roleId:role.roleId,
        route:"fixture-"+role.roleId+"/reviewer",receiverId:randomUUID()}))};
    let state=createDispatch(plan);
    const callCounts=[0,0],arrived=new Set(),readHistory=[[],[]];
    let release,overlap=false;
    const barrier=new Promise(resolve=>release=resolve);
    function assemble(receipts){
        if(receipts.length!==2 || receipts.some((receipt,i)=>receipt.kind!=="completed" ||
            receipt.roleId!==plan.roles[i].roleId || receipt.route!==plan.roles[i].route ||
            receipt.receiverId!==plan.roles[i].receiverId || receipt.requestId!==plan.requestId ||
            receipt.generation!==plan.generation))return undefined;
        try {
            const [how,why]=receipts.map(receipt=>JSON.parse(receipt.text));
            assert.deepEqual(how.claims,facts.how.claims);
            for(const claim of how.claims){
                const actual=git("show",commits[1]+":"+claim.file);
                assert.equal(actual.split("\n")[claim.line-1],claim.quote);
                assert.equal(sha(actual),claim.sourceSha);
            }
            assert.deepEqual(why.recorded,facts.why.recorded);
            for(const record of why.recorded){
                assert.equal(git("show","-s","--format=%s",record.commit).trim(),record.quote);
                assert.equal(sha(git("show","--no-ext-diff","--no-textconv","--format=%H%n%s","--no-renames",record.commit)),record.historySha);
            }
            assert.deepEqual(why.inferences,facts.why.inferences);
            assert.deepEqual(why.unknowns,unknowns);
            return [...how.claims.map(claim=>claim.claim+" ("+claim.file+":"+claim.line+")"),
                ...why.recorded.map(record=>"Recorded rationale: "+record.quote+" ("+record.commit+")"),
                ...why.inferences,...why.unknowns].join("\n");
        }catch{return undefined;}
    }
    nativeStarted=true;
    const outcomes=await Promise.all(roles.map(async (role,index)=>{
        const correlation={...plan.roles[index],generation:plan.generation,requestId:plan.requestId};
        const model={provider:"fixture-"+role.roleId,id:"reviewer",api:"fixture-api"};
        const ctx={isProjectTrusted:()=>true,model:{provider:"primary",id:"primary"},scopedModels:[],
            modelRegistry:{find:()=>model,hasConfiguredAuth:()=>true,streamSimple(actual,prompt,requestOptions){
                assert.equal(actual,model);assert.equal(requestOptions.maxRetries,0);
                const input=JSON.parse(prompt.messages[0].content), step=callCounts[index]++;
                assert.equal(input.role,role.roleId);
                assert.equal(input.brief,role.brief);
                assert.deepEqual(input.approvedNames,role.sources.map(source=>source.name));
                assert.deepEqual(input.verifiedReads,role.sources.slice(0,step));
                assert.deepEqual(prompt.tools.map(tool=>tool.name),step<role.sources.length?["read_snapshot"]:[]);
                readHistory[index].push(input.verifiedReads.map(source=>sha(source.text)));
                return {result:async()=>{
                    if(step===0){
                        arrived.add(role.roleId);
                        if(arrived.size===2){
                            try{
                                assert.equal((await readdir(scratch)).filter(name=>name.startsWith("azhou-native-review-")).length,2);
                                assert.deepEqual(dispatchReceipts(state),[]);
                                overlap=true;
                            }finally{release();}
                        }
                        await barrier;
                    }
                    const identity={provider:model.provider,model:model.id};
                    if(step<role.sources.length)return {...identity,stopReason:"toolUse",content:[{type:"toolCall",name:"read_snapshot",
                        id:"read-"+step,arguments:{name:role.sources[step].name}}]};
                    return {...identity,stopReason:"stop",content:[{type:"text",text:JSON.stringify(syntheticReply(role.roleId,input.verifiedReads))}]};
                }};
            }}};
        state=transitionDispatch(state,{...correlation,kind:"started"});
        const outcome=await runNativeReviewer({...correlation,brief:role.brief,sources:role.sources},
            {...options,signal:new AbortController().signal,bridge:createNativeRegistryBridge(ctx,correlation.route,model)});
        state=transitionDispatch(state,{...correlation,...outcome});
        return outcome;
    }));
    nativeExited=true;
    console.log(JSON.stringify({overlap,callCounts,outcomes:outcomes.map(({kind,failureCode})=>({kind,failureCode}))}));
    assert.ok(overlap);
    assert.deepEqual(callCounts,[4,3]);
    assert.deepEqual(readHistory,roles.map(role=>[...Array(role.sources.length+1)].map((_,i)=>role.sources.slice(0,i).map(source=>sha(source.text)))));
    assert.ok(outcomes.every(outcome=>outcome.kind==="completed"));
    const receipts=dispatchReceipts(state), teaching=assemble(receipts);
    assert.ok(teaching && [...unknowns,...facts.why.inferences].every(hedge=>teaching.includes(hedge)));
    assert.equal(assemble(receipts.slice(0,1)),undefined);
    assert.equal(assemble([receipts[0],{...receipts[1],receiverId:receipts[0].receiverId}]),undefined);
    for(const mutate of [why=>why.recorded[0].quote+=" invented",why=>why.recorded[0].commit=commits[1],
        why=>why.unknowns.pop(),why=>why.inferences[0]="Safe under concurrency.",why=>why.recorded[0].historySha="0".repeat(64)]){
        const why=structuredClone(facts.why);mutate(why);
        assert.equal(assemble([receipts[0],{...receipts[1],text:JSON.stringify(why)}]),undefined);
    }
    for(const mutate of [how=>how.claims[0].line=99,how=>how.claims[0].quote+=" invented",
        how=>how.claims[0].sourceSha="0".repeat(64)]){
        const how=structuredClone(facts.how);mutate(how);
        assert.equal(assemble([{...receipts[0],text:JSON.stringify(how)},receipts[1]]),undefined);
    }
    assert.equal(git("status","--porcelain"),"");
    assert.equal(git("rev-parse","HEAD").trim(),commits[1]);
    assert.deepEqual(await Promise.all(sources.map(source=>readFile(join(project,source.name),"utf8"))),sources.map(source=>source.text));
    assert.deepEqual(await readdir(scratch),[]);
    console.log(JSON.stringify({mode:"synthetic-native",overlap,commits,sourceSha:sources.map(source=>sha(source.text)),
        historySha:historical.map(source=>sha(source.text)),callCounts,receiptKinds:receipts.map(receipt=>receipt.kind),
        negativeAssemblyCases:10,sameCodeDifferentRationale:true,behaviorProbes:5,unchanged:true,cleanup:true,modelCalls:0}));
}finally{
    if(priorTmpdir===undefined)delete process.env.TMPDIR;else process.env.TMPDIR=priorTmpdir;
    if((!nativeStarted||nativeExited) && (await readdir(scratch)).length===0){
        await rm(project,{recursive:true});await rmdir(scratch);await rmdir(fixture);
    }else console.error("Fixture retained after unverified native cleanup; do not remove while a child may remain.");
}
