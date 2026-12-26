import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { createServer } from "node:http";
import { test } from "node:test";
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync, rmSync, symlinkSync, linkSync, chmodSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import activate from "../plugins/pi/index.ts";
import { parseExactRoute, resolveExactRoute, compatibilityRequestOptions, strictCrossJudgeEndpoint, strictCrossJudgeRequestOptions } from "../plugins/pi/route-contract.ts";

const selection = "review-provider/review-model";
const identity = { provider: "review-provider", id: "review-model", api: "openai-completions" };
const primary = { provider: "primary", id: "primary-model", api: "openai-completions" };

function make({ flag = selection, roleFlag, nativeFlags = {}, cwd, trusted = true, route = identity, result, scopedModels = [], current = primary, auth = true, failAt, localeEnv = { LC_ALL: "C" } } = {}) {
    const commands = new Map();
    const descriptions = new Map();
    const flagDescriptions = new Map();
    const hooks = new Map();
    const requests = [];
    const notices = [];
    const searched = [];
    const pi = {
        registerCommand: (name, handler) => { commands.set(name, handler.handler); descriptions.set(name, handler.description); },
        registerFlag: (name, flag) => flagDescriptions.set(name, flag.description),
        getFlag: (name) => name === "azhou-cast-role" ? roleFlag : name === "azhou-cast-reviewer" ? flag : nativeFlags[name],
        on: (name, handler) => hooks.set(name, handler),
    };
    const response = {
        provider: identity.provider, model: identity.id, stopReason: "stop",
        content: [{ type: "text", text: "Use a counterexample." }],
    };
    const ctx = {
        cwd,
        isProjectTrusted: () => trusted,
        isIdle: () => true,
        model: current,
        scopedModels,
        ui: { notify: (...args) => notices.push(args) },
        modelRegistry: {
            find: (...args) => { searched.push(args); if (failAt === "find") throw new Error("private registry failure"); return route; },
            hasConfiguredAuth: () => { if (failAt === "auth") throw new Error("private auth failure"); return auth; },
            streamSimple: (...args) => {
                requests.push(args);
                return { result: () => result?.(args[2].signal) ?? Promise.resolve(response) };
            },
        },
    };
    const keys = ["LC_ALL", "LC_MESSAGES", "LANG"];
    const previous = Object.fromEntries(keys.map(key => [key, process.env[key]]));
    try {
        for (const key of keys) {
            if (localeEnv[key] === undefined) delete process.env[key];
            else process.env[key] = localeEnv[key];
        }
        activate(pi);
    } finally {
        for (const key of keys) {
            if (previous[key] === undefined) delete process.env[key];
            else process.env[key] = previous[key];
        }
    }
    const dispatch = (brief = "Check the supplied claim: two equals three.") => commands.get("azhou-cast")(brief, ctx);
    const nativeDispatch = (input) => commands.get("azhou-cast-native")(input, ctx);
    const explainDispatch = (input) => commands.get("azhou-cast-explain")(input, ctx);
    const buildDispatch = (input) => commands.get("azhou-cast-build")(input, ctx);
    const judgeDispatch = input => commands.get("azhou-cast-cross-judge")(input, ctx);
    const check = (args = "") => commands.get("azhou-cast-check")(args, ctx);
    const cancel = () => commands.get("azhou-cast-cancel")("", ctx);
    const flush = () => new Promise((ok) => setImmediate(ok));
    return { dispatch, nativeDispatch, explainDispatch, buildDispatch, judgeDispatch, check, cancel, flush, searched, requests, notices, hooks, ctx, descriptions, flagDescriptions };
}

test("Pi Cast follows the same locale as Workbench without changing command and flag IDs", async () => {
    const chinese = make({ flag: "", localeEnv: { LC_ALL: "zh_CN.UTF-8", LANG: "en_US.UTF-8" } });
    const english = make({ flag: "", localeEnv: { LC_ALL: "C.UTF-8", LANG: "zh_CN.UTF-8" } });
    assert.deepEqual([...chinese.descriptions.keys()], ["azhou-cast", "azhou-cast-native", "azhou-cast-build", "azhou-cast-explain", "azhou-cast-cross-judge", "azhou-cast-cancel", "azhou-cast-check"]);
    assert.deepEqual([...chinese.descriptions.keys()], [...english.descriptions.keys()]);
    assert.deepEqual([...chinese.flagDescriptions.keys()], [...english.flagDescriptions.keys()]);
    for (const description of [...chinese.descriptions.values(), ...chinese.flagDescriptions.values()]) assert.match(description, /[\u3400-\u9fff]/u);
    for (const description of [...english.descriptions.values(), ...english.flagDescriptions.values()]) assert.doesNotMatch(description, /[\u3400-\u9fff]/u);
    for (const [localeEnv, expected] of [
        [{ LC_ALL: "C", LC_MESSAGES: "zh_CN.UTF-8" }, /Route not configured/],
        [{ LC_ALL: "C.UTF-8", LANG: "zh_CN.UTF-8" }, /Route not configured/],
        [{ LC_ALL: "POSIX", LANG: "zh_CN.UTF-8" }, /Route not configured/],
        [{ LC_MESSAGES: "zh_CN.UTF-8", LANG: "en_US.UTF-8" }, /未配置路由/],
        [{ LANG: "zh_CN.UTF-8" }, /未配置路由/],
        [{ LC_ALL: "de_DE.UTF-8", LANG: "zh_CN.UTF-8" }, /Route not configured/],
    ]) {
        const h = make({ flag: "", localeEnv });
        await h.check();
        assert.match(h.notices.at(-1)[0], expected);
        assert.equal(h.requests.length, 0);
        assert.equal(h.searched.length, 0);
    }
    await chinese.check();
    assert.match(chinese.notices.at(-1)[0], /未配置路由.*未发送请求/);
    await chinese.dispatch();
    assert.match(chinese.notices.at(-1)[0], /未完成委派.*审查者/);
    await chinese.nativeDispatch("{}");
    assert.match(chinese.notices.at(-1)[0], /启动器.*哈希/);
    assert.equal(chinese.requests.length, 0);
});

test("Pi Cast localizes safety notices but preserves machine failure codes and provider output", async () => {
    const localeEnv = { LANG: "zh_CN.UTF-8" };
    const failed = make({ localeEnv, result: () => Promise.reject(new Error("PRIVATE_ERROR")) });
    await failed.dispatch();
    await failed.flush();
    assert.match(failed.notices.at(-1)[0], /未完成委派.*provider_error/);
    assert.doesNotMatch(failed.notices.at(-1)[0], /PRIVATE_ERROR/);
    const succeeded = make({ localeEnv });
    await succeeded.dispatch();
    await succeeded.flush();
    assert.match(succeeded.notices.at(-1)[0], /review-provider\/review-model.*未经验证的审查\nUse a counterexample\./);
    assert.equal(succeeded.requests.length, 1);
});

test("no route, trust denied, or malformed model never contacts the registry", async () => {
    for (const settings of [{ flag: "" }, { trusted: false }, { flag: "wrong" }]) {
        const h = make(settings);
        await h.dispatch();
        assert.equal(h.searched.length, 0);
        assert.equal(h.requests.length, 0);
        assert.match(h.notices.at(-1)[0], /handoff, not completed delegation/i);
    }
});

test("provider+model configure exact lookup without primary inheritance or host scope expansion", async () => {
    const h = make();
    await h.dispatch();
    await h.flush();
    assert.deepEqual(h.searched, [["review-provider", "review-model"]]);
    const [model, context, options] = h.requests[0];
    assert.deepEqual(model, identity);
    assert.deepEqual(context.tools, []);
    assert.equal(context.messages.length, 1);
    assert.equal(context.messages[0].content, "Check the supplied claim: two equals three.");
    assert.ok(options.maxTokens <= 800);
    assert.equal(options.maxRetries, 0);
    assert.doesNotMatch(JSON.stringify(context), /primary-model/);
    assert.match(h.notices.at(-1)[0], /review-provider\/review-model.*Use a counterexample/s);

    for (const settings of [
        { route: primary },
        { current: identity },
        { scopedModels: [{ model: primary }] },
        { flag: "anthropic/model" },
        { flag: "review-provider/claude-sonnet" },
        { route: { ...identity, api: "anthropic-messages" } },
        { route: { ...identity, api: "pi-virtual" } },
    ]) {
        const blocked = make(settings);
        await blocked.dispatch();
        assert.equal(blocked.requests.length, 0);
        assert.match(blocked.notices.at(-1)[0], /handoff, not completed delegation/i);
    }
});

test("the explicitly selected non-Claude GLM Flash loopback messages route is admitted narrowly",async()=>{
    const route={provider:"compat-fixture",id:"fixture/GLM-5.3-Flash",api:"anthropic-messages",
        name:"GLM-5.3-Flash",baseUrl:"http://127.0.0.1:12345/v1"};
    const flag=route.provider+"/"+route.id;
    const reply={provider:route.provider,model:route.id,stopReason:"stop",content:[{type:"text",text:"reviewed"}]};
    const accepted=make({flag,route,result:()=>Promise.resolve(reply)});
    await accepted.dispatch();
    await accepted.flush();
    assert.equal(accepted.requests.length,1);
    assert.match(accepted.notices.at(-1)[0],/reviewed/);
    for(const candidate of [
        {...route,api:"pi-virtual"},
        {...route,name:"Claude fallback"},
        {...route,baseUrl:"https://api.anthropic.com"},
        {...route,baseUrl:"http://evil.example/v1"},
        {...route,baseUrl:"http://127.1/v1"},
        {...route,baseUrl:"http://localhost/v1"},
        {...route,baseUrl:"http://[::ffff:127.0.0.1]/v1"},
        {...route,baseUrl:"http://2130706433/v1"},
        {...route,baseUrl:"http://127.0.0.1:12345@evil.example/v1"},
        {...route,baseUrl:"http://127.0.0.1:12345/v1?route=other"},
        {...route,baseUrl:"http://127.0.0.1:12345/v1#other"},
        {...route,baseUrl:"http://127.0.0.1:12345/v1/../other"},
        {...route,baseUrl:"http://127.0.0.1:12345/v1/%2e%2e/other"},
        {...route,compat:{allowedFallbackModels:[{model:"other"}]}},
        {...route,compat:{allowedFallbackModels:{model:"other"}}},
        {...route,baseUrl:undefined},
    ]){
        const blocked=make({flag,route:candidate,result:()=>Promise.resolve(reply)});
        await blocked.dispatch();
        assert.equal(blocked.requests.length,0,JSON.stringify(candidate));
    }
    for(const settings of [
        {flag,route,current:route},{flag,route,auth:false},{flag,route:null},
        {flag,route,scopedModels:[{model:primary}]},
        {flag:route.provider+"/other-model",route:{...route,id:"other-model"}},
        {flag:route.provider+"/fixture/../GLM-5.3-Flash",route:{...route,id:"fixture/../GLM-5.3-Flash"}},
        {flag:route.provider+"/fixture//GLM-5.3-Flash",route:{...route,id:"fixture//GLM-5.3-Flash"}},
        {flag:route.provider+"/glm-5.3-flash",route:{...route,id:"glm-5.3-flash"}},
        {flag:"anthropic-fixture/"+route.id,route:{...route,provider:"anthropic-fixture"}},
        {flag:route.provider+"/claude-fixture",route:{...route,id:"claude-fixture"}},
        {flag:selection,route:{...identity,baseUrl:"https://api.anthropic.com/v1"}},
        {flag:selection,route:{...identity,baseUrl:"https://api.claude.ai./v1"}},
    ]){
        const blocked=make(settings);
        await blocked.dispatch();
        assert.equal(blocked.requests.length,0);
    }
    for(const responseModel of ["other-model",""]){
        const mismatch=make({flag,route,result:()=>Promise.resolve({...reply,responseModel})});
        await mismatch.dispatch();await mismatch.flush();
        assert.doesNotMatch(mismatch.notices.at(-1)[0],/reviewed/);
        assert.match(mismatch.notices.at(-1)[0],/handoff, not completed delegation/i);
    }
});

test("ordinary text reviewer retains existing non-retired version alias behavior",async()=>{
    const response={provider:identity.provider,model:identity.id,stopReason:"stop",content:[{type:"text",text:"legacy alias review"}]};
    const ordinary=make({result:()=>Promise.resolve({...response,responseModel:"review-model-version"})});
    await ordinary.dispatch();await ordinary.flush();
    assert.match(ordinary.notices.at(-1)[0],/legacy alias review/);
    const retired=make({result:()=>Promise.resolve({...response,responseModel:"claude-fallback"})});
    await retired.dispatch();await retired.flush();
    assert.doesNotMatch(retired.notices.at(-1)[0],/legacy alias review/);
    assert.match(retired.notices.at(-1)[0],/handoff, not completed delegation/i);
});

test("Messages compatibility fetch rejects route or payload substitution before HTTP and permits one redirect-free request",async(t)=>{
    const model={api:"anthropic-messages",id:"fixture/GLM-5.3-Flash",baseUrl:"http://127.0.0.1:12345/compat"};
    const fetch=compatibilityRequestOptions(model).fetch;
    const observed=[];
    t.mock.method(globalThis,"fetch",async request=>{observed.push(request);return new Response("ok");});
    const path=model.baseUrl+"/v1/messages?beta=true";
    const body=JSON.stringify({model:model.id,messages:[]});
    const post={method:"POST",body};
    for(const [url,options] of [
        [model.baseUrl+"/other",post],["http://127.0.0.1:12346/compat/v1/messages",post],
        [path,{method:"GET"}],[path,{...post,body:JSON.stringify({model:"other"})}],
        [path,{...post,body:JSON.stringify({model:model.id,fallbacks:[{model:"other"}]})}],
    ])await assert.rejects(fetch(url,options),/Compatibility route/);
    assert.equal(observed.length,0);
    await fetch(path,post);
    assert.equal(observed.length,1);
    assert.equal(observed[0].redirect,"error");
    assert.equal(observed[0].url,path);
    assert.equal((await observed[0].json()).model,model.id);
    await assert.rejects(fetch(path,post),/request limit/);
    assert.equal(observed.length,1);
    const concurrent=compatibilityRequestOptions(model).fetch;
    const outcomes=await Promise.allSettled([concurrent(path,post),concurrent(path,post)]);
    assert.equal(outcomes.filter(outcome=>outcome.status==="fulfilled").length,1);
    assert.equal(observed.length,2);
});

test("cancel and session switch abort a child without exposing stale output", async () => {
    for (const event of ["cancel", "session_before_switch", "session_before_fork", "session_before_tree", "session_shutdown"]) {
        let settle;
        const h = make({ result: () => new Promise((resolve) => { settle = resolve; }) });
        await h.dispatch();
        const signal = h.requests[0][2].signal;
        await h.dispatch();
        assert.equal(h.requests.length, 1);
        if (event === "cancel") await h.cancel();
        else await h.hooks.get(event)({ type: event }, h.ctx);
        assert.equal(signal.aborted, true);
        settle({ provider: identity.provider, model: identity.id, stopReason: "stop",
            content: [{ type: "text", text: "SHOULD_NOT_APPEAR" }] });
        await h.flush();
        assert.doesNotMatch(h.notices.map(([text]) => text).join(" "), /SHOULD_NOT_APPEAR/);
    }
});

test("wrong-model, tool call, failed and empty responses never pass as reviewer output", async () => {
    for (const response of [
        { provider: "other", model: identity.id, stopReason: "stop", content: [{ type: "text", text: "not ok" }] },
        { provider: identity.provider, model: identity.id, stopReason: "toolUse", content: [{ type: "toolCall", name: "bash" }] },
        { provider: identity.provider, model: identity.id, stopReason: "error", content: [], errorMessage: "private provider text" },
        { provider: identity.provider, model: identity.id, stopReason: "stop", content: [] },
        { provider: identity.provider, model: identity.id, stopReason: "length", content: [{ type: "text", text: "partial private output" }] },
        { provider: identity.provider, model: identity.id, stopReason: "stop", content: [{ type: "text", text: "x".repeat(6001) }] },
    ]) {
        const h = make({ result: () => Promise.resolve(response) });
        await h.dispatch();
        await h.flush();
        const last = h.notices.at(-1)[0];
        assert.match(last, /handoff, not completed delegation/i);
        assert.doesNotMatch(last, /private provider text|not ok|bash|partial private output|xxxx/);
    }
});


test("a thrown provider error discloses no details, and a later request can complete", async () => {
    let calls = 0;
    const result = () => {
        if (++calls === 1) throw new Error("private provider failure");
        return Promise.resolve({ provider: identity.provider, model: identity.id, stopReason: "stop",
            content: [{ type: "text", text: "A current review." }] });
    };
    const h = make({ result });
    await h.dispatch();
    await h.flush();
    assert.match(h.notices.at(-1)[0], /handoff, not completed delegation.*provider_error/);
    assert.doesNotMatch(h.notices.at(-1)[0], /private provider failure/);
    await h.dispatch();
    await h.flush();
    assert.equal(h.requests.length, 2);
    assert.match(h.notices.at(-1)[0], /unverified review\nA current review\./);
});

test("registry failures, unavailable exact identities and absent configured auth fail closed", async () => {
    for (const settings of [
        { route: null },
        { route: { ...identity, provider: "different-provider" } },
        { auth: false },
        { failAt: "find" },
        { failAt: "auth" },
        { scopedModels: [{ model: { ...identity, provider: "different-provider" } }] },
    ]) {
        const h = make(settings);
        await h.dispatch();
        assert.deepEqual(h.searched, [[identity.provider, identity.id]]);
        assert.equal(h.requests.length, 0);
        assert.match(h.notices.at(-1)[0], /handoff, not completed delegation/i);
        assert.doesNotMatch(h.notices.at(-1)[0], /private registry failure|private auth failure/);
    }
});

test("shared route preflight rejects forged or retired route data before registry lookup", () => {
    const { ctx, searched } = make();
    for (const route of [
        { provider: identity.provider, model: identity.id, label: "other-provider/review-model" },
        { provider: "anthropic", model: "model", label: "anthropic/model" },
        { provider: identity.provider, model: identity.id, label: "auto" },
    ]) assert.equal(resolveExactRoute(route, ctx), undefined);
    assert.deepEqual(searched, []);
    const exact = parseExactRoute(selection);
    assert.deepEqual(resolveExactRoute(exact, ctx), identity);
    assert.deepEqual(searched, [[identity.provider, identity.id]]);
});

test("explicit trusted project role config is consumed only when exact selector pins the route", { skip: typeof process.getuid !== "function" }, async () => {
    const cwd = mkdtempSync(join(tmpdir(), "cast-role-test-"));
    try {
        mkdirSync(join(cwd, ".pi"), { mode: 0o700 });
        const config = join(cwd, ".pi", "azhou-cast-roles.json");
        const role = { id: "reviewer", transport: "text", route: selection, effort: "off" };
        const write = (roles) => writeFileSync(config, JSON.stringify({schema:"azhou-cast.roles.v1", roles}), {mode:0o600});
        write([role]);
        const settings = { flag: "", roleFlag: "reviewer=" + selection, cwd };
        const ok = make(settings);
        await ok.dispatch();
        await ok.flush();
        assert.equal(ok.requests.length, 1);
        assert.equal(ok.requests[0][2].reasoning, undefined);
        assert.deepEqual(ok.searched, [[identity.provider, identity.id]]);
        for (const blocked of [
            { ...settings, trusted: false }, { ...settings, flag: selection },
            { ...settings, roleFlag: "unknown=" + selection },
            { ...settings, roleFlag: "reviewer=other-provider/review-model" },
            { ...settings, roleFlag: undefined },
        ]) {
            const h = make(blocked);
            await h.dispatch();
            assert.equal(h.requests.length, 0);
            assert.equal(h.searched.length, 0);
        }
        for (const roles of [
            [{ ...role, route: "other-provider/review-model" }],
            [{ ...role, transport: "native" }],
            [{ ...role, effort: "high" }],
            [role, role],
            [{ ...role, unexpected: true }],
        ]) {
            write(roles);
            const h = make(settings);
            await h.dispatch();
            assert.equal(h.requests.length, 0);
            assert.equal(h.searched.length, 0);
        }
        write([role]);
        chmodSync(config, 0o666);
        const writable = make(settings);
        await writable.dispatch();
        assert.equal(writable.requests.length, 0);
        assert.equal(writable.searched.length, 0);
        chmodSync(config, 0o600);
        writeFileSync(config, "x".repeat(16_385));
        const oversized = make(settings);
        await oversized.dispatch();
        assert.equal(oversized.requests.length, 0);
        assert.equal(oversized.searched.length, 0);
        rmSync(config);
        const foreign = join(cwd, "foreign.json");
        writeFileSync(foreign, JSON.stringify({schema:"azhou-cast.roles.v1",roles:[role]}));
        symlinkSync(foreign, config);
        const linked = make(settings);
        await linked.dispatch();
        assert.equal(linked.requests.length, 0);
        assert.equal(linked.searched.length, 0);
        rmSync(config);
        linkSync(foreign, config);
        const hardlinked = make(settings);
        await hardlinked.dispatch();
        assert.equal(hardlinked.requests.length, 0);
        assert.equal(hardlinked.searched.length, 0);
    } finally {
        rmSync(cwd, { recursive: true, force: true });
    }
});

test("explicit role preflight checks the same registry consumer without dispatch or mutation", { skip: typeof process.getuid !== "function" }, async () => {
    const cwd = mkdtempSync(join(tmpdir(), "cast-role-check-"));
    try {
        mkdirSync(join(cwd, ".pi"), { mode: 0o700 });
        const config = join(cwd, ".pi", "azhou-cast-roles.json");
        const roles = [
            { id:"reviewer", transport:"text", route:selection, effort:"off" },
            { id:"native-reviewer", transport:"native", route:selection, effort:"off" },
            { id:"native-builder", transport:"native-build", route:selection, effort:"off" },
            { id:"native-explainer", transport:"native-explain", route:selection, effort:"off" },
        ];
        const sheet = JSON.stringify({schema:"azhou-cast.roles.v1",roles});
        writeFileSync(config,sheet,{mode:0o600});
        for (const role of roles) {
            const h = make({flag:"",roleFlag:role.id+"="+selection,cwd});
            await h.check();
            assert.match(h.notices.at(-1)[0], /Route eligible/);
            assert.ok(h.notices.at(-1)[0].includes(role.id+" ("+role.transport+")"));
            assert.deepEqual(h.searched, [[identity.provider, identity.id]]);
            assert.equal(h.requests.length, 0);
        }
        const legacy = make({cwd});
        await legacy.check();
        assert.match(legacy.notices.at(-1)[0], /Route eligible/);
        assert.equal(legacy.requests.length, 0);
        const settings = {flag:"",roleFlag:"reviewer="+selection,cwd};
        for (const blocked of [
            {...settings, route:null}, {...settings, auth:false}, {...settings, current:identity},
            {...settings, scopedModels:[{model:primary}]}, {...settings, failAt:"auth"}, {...settings, failAt:"find"},
        ]) {
            const h = make(blocked);
            await h.check();
            assert.match(h.notices.at(-1)[0], /Route unavailable/);
            assert.deepEqual(h.searched, [[identity.provider, identity.id]]);
            assert.equal(h.requests.length, 0);
            assert.doesNotMatch(h.notices.at(-1)[0], /private registry failure|private auth failure/);
        }
        for (const blocked of [
            {...settings, trusted:false}, {...settings, flag:selection},
            {...settings, roleFlag:"unknown="+selection}, {...settings, roleFlag:"reviewer=auto"},
            {...settings, roleFlag:"reviewer=inherit-parent"},
            {...settings, roleFlag:"reviewer=other-provider/review-model"},
        ]) {
            const h = make(blocked);
            await h.check();
            assert.match(h.notices.at(-1)[0], /Route not configured/);
            assert.deepEqual(h.searched, []);
            assert.equal(h.requests.length, 0);
        }
        const args = make(settings);
        await args.check("PRIVATE_PAYLOAD");
        assert.match(args.notices.at(-1)[0], /takes no arguments/);
        assert.deepEqual(args.searched, []);
        assert.equal(args.requests.length, 0);
        assert.doesNotMatch(args.notices.at(-1)[0], /PRIVATE_PAYLOAD/);
        assert.equal(readFileSync(config,"utf8"),sheet);
    } finally {
        rmSync(cwd,{recursive:true,force:true});
    }
});

test("native and text entry points cannot consume the other role or invoke without reviewed launch pins", { skip: typeof process.getuid !== "function" }, async () => {
    const cwd = mkdtempSync(join(tmpdir(), "cast-native-role-"));
    try {
        mkdirSync(join(cwd, ".pi"), { mode: 0o700 });
        const role = { id: "reviewer", transport: "text", route: selection, effort: "off" };
        const native = { ...role, id: "native-reviewer", transport: "native" };
        writeFileSync(join(cwd, ".pi", "azhou-cast-roles.json"), JSON.stringify({schema:"azhou-cast.roles.v1", roles:[role,native]}),{mode:0o600});
        const settings = { flag:"",cwd,roleFlag:"native-reviewer=" + selection };
        const input=JSON.stringify({brief:"Approved",sources:[{name:"fixture.txt",text:"Synthetic"}]});
        const h=make(settings);
        await h.dispatch();
        await h.nativeDispatch(input);
        assert.deepEqual(h.searched, []);
        assert.deepEqual(h.requests, []);
        const flags = {
            "azhou-cast-native-pi": "/nonexistent/pi", "azhou-cast-native-sandbox": "/nonexistent/sandbox",
            "azhou-cast-native-pi-sha256": "0".repeat(64), "azhou-cast-native-sandbox-sha256": "0".repeat(64),
        };
        const wrongRole = make({...settings,roleFlag:"reviewer="+selection,nativeFlags:flags});
        await wrongRole.nativeDispatch(input);
        assert.deepEqual(wrongRole.searched, []);
        assert.deepEqual(wrongRole.requests, []);
        const invalid = make({...settings,nativeFlags:flags});
        await invalid.nativeDispatch(JSON.stringify({brief:"Approved",sources:[{name:"../outside",text:"Synthetic"}]}));
        assert.deepEqual(invalid.requests, []);
    } finally {
        rmSync(cwd, {recursive:true,force:true});
    }
});


test("builder requires its own exact trusted role, reviewed launch pins and bounded output names", {skip:typeof process.getuid!=="function"}, async()=>{
    const cwd=mkdtempSync(join(tmpdir(),"cast-build-role-"));
    try {
        mkdirSync(join(cwd,".pi"),{mode:0o700});
        const rows=[{id:"reviewer",transport:"text",route:selection,effort:"off"},
            {id:"native-reviewer",transport:"native",route:selection,effort:"off"},
            {id:"native-builder",transport:"native-build",route:selection,effort:"off"}];
        writeFileSync(join(cwd,".pi","azhou-cast-roles.json"),JSON.stringify({schema:"azhou-cast.roles.v1",roles:rows}),{mode:0o600});
        const flags={"azhou-cast-native-pi":"/nonexistent/pi","azhou-cast-native-sandbox":"/nonexistent/sandbox",
            "azhou-cast-native-pi-sha256":"0".repeat(64),"azhou-cast-native-sandbox-sha256":"0".repeat(64)};
        const valid={brief:"Return the approved result",sources:[{name:"fixture.txt",text:"Synthetic"}],outputs:["result.txt"]};
        const settings={flag:"",cwd,roleFlag:"native-builder="+selection,nativeFlags:flags};
        for(const [config,payload] of [
            [{...settings,trusted:false},valid],
            [{...settings,roleFlag:"reviewer="+selection},valid],
            [{...settings,roleFlag:"native-reviewer="+selection},valid],
            [{...settings,roleFlag:"native-builder=other-provider/review-model"},valid],
            [{...settings,flag:selection},valid],
            [{...settings,nativeFlags:{}},valid],
            [settings,{...valid,outputs:["../outside.txt"]}],
            [settings,{...valid,outputs:["Result.txt","result.txt"]}],
            [settings,{...valid,outputs:[]}],
            [settings,{...valid,path:cwd}],
            [settings,{...valid,sources:[{name:"../outside.txt",text:"Synthetic"}]}],
        ]) {
            const h=make(config);
            await h.buildDispatch(JSON.stringify(payload));
            assert.equal(h.requests.length,0);
            assert.match(h.notices.at(-1)[0],/handoff, not completed delegation/);
        }
        const cross=make(settings);
        await cross.dispatch();
        await cross.nativeDispatch(JSON.stringify({brief:valid.brief,sources:valid.sources}));
        assert.equal(cross.searched.length,0);
        assert.equal(cross.requests.length,0);
    } finally {
        rmSync(cwd,{recursive:true,force:true});
    }
});

test("queued text cancellation before provider dispatch makes zero requests",async()=>{
    const h=make();
    const dispatched=h.dispatch();
    await h.cancel();
    await dispatched;
    await h.flush();
    assert.equal(h.requests.length,0);
    assert.match(h.notices.at(-1)[0],/cancelled/);
    assert.doesNotMatch(h.notices.at(-1)[0],/provider_error/);
});

test("bounded explanation requires its own exact trusted native-explainer role and never consumes another role", {skip:typeof process.getuid!=="function"}, async()=>{
    const cwd=mkdtempSync(join(tmpdir(),"cast-explain-role-"));
    try {
        mkdirSync(join(cwd,".pi"),{mode:0o700});
        const rows=[{id:"native-explainer",transport:"native-explain",route:selection,effort:"off"},
            {id:"native-reviewer",transport:"native",route:selection,effort:"off"}];
        writeFileSync(join(cwd,".pi","azhou-cast-roles.json"),JSON.stringify({schema:"azhou-cast.roles.v1",roles:rows}),{mode:0o600});
        const flags={"azhou-cast-native-pi":"/nonexistent/pi","azhou-cast-native-sandbox":"/nonexistent/sandbox",
            "azhou-cast-native-pi-sha256":"0".repeat(64),"azhou-cast-native-sandbox-sha256":"0".repeat(64)};
        const payload={brief:"Explain reserve",sources:[{name:"fixture.txt",text:"Synthetic"}]};
        const settings={flag:"",cwd,roleFlag:"native-explainer="+selection,nativeFlags:flags};
        for(const [config,input] of [[{...settings,trusted:false},payload],
            [{...settings,roleFlag:"native-reviewer="+selection},payload],
            [{...settings,roleFlag:"native-explainer=other/model"},payload],
            [{...settings,flag:selection},payload],
            [{...settings,nativeFlags:{}},payload],
            [settings,{...payload,outputs:["result.txt"]}],
            [settings,{...payload,sources:[{name:"../outside",text:"secret"}]}]]) {
            const h=make(config); await h.explainDispatch(JSON.stringify(input));
            assert.equal(h.requests.length,0);
            assert.match(h.notices.at(-1)[0],/handoff, not completed delegation/);
        }
        const cross=make(settings);
        await cross.dispatch();
        await cross.nativeDispatch(JSON.stringify(payload));
        await cross.buildDispatch(JSON.stringify({...payload,outputs:["result.txt"]}));
        assert.equal(cross.searched.length,0);
        assert.equal(cross.requests.length,0);
        const missing=make({...settings,auth:false});
        await missing.explainDispatch(JSON.stringify(payload));
        assert.deepEqual(missing.searched,[[identity.provider,identity.id]]);
        assert.equal(missing.requests.length,0);
        assert.match(missing.notices.at(-1)[0],/exact explainer is unavailable/);
    } finally {rmSync(cwd,{recursive:true,force:true});}
});

test("v2 cross judge preflight binds exact sheet bytes and selected route without dispatch",{skip:typeof process.getuid!=="function"},async()=>{
    const cwd=mkdtempSync(join(tmpdir(),"cast-judge-role-"));
    try{
        mkdirSync(join(cwd,".pi"));
        const file=join(cwd,".pi","azhou-cast-roles.json");
        const parent={route:"primary/primary-model",vendor:"alpha",api:"openai-completions",baseUrl:"http://127.0.0.1:10001"};
        const same={route:"same/same-model",vendor:"alpha",api:"openai-completions",baseUrl:"http://127.0.0.1:10002",effort:"off"};
        const judge={route:"judge/judge-model",vendor:"beta",api:"openai-completions",baseUrl:"http://127.0.0.1:10003",effort:"off"};
        const role={id:"native-cross-judge",transport:"native-judge",parent,pool:[same,judge]};
        const physical=row=>({provider:row.route.split("/")[0],id:row.route.split("/")[1],api:row.api,baseUrl:row.baseUrl,reasoning:false});
        const models=new Map([parent,same,judge].map(row=>[row.route,physical(row)]));
        const settings={flag:"",roleFlag:"native-cross-judge",cwd,current:physical(parent),nativeFlags:{
            "azhou-cast-native-pi":"/not-present","azhou-cast-native-pi-sha256":"0".repeat(64),
            "azhou-cast-native-sandbox":"/not-present","azhou-cast-native-sandbox-sha256":"0".repeat(64)}};
        const makeJudge=(opts={})=>{
            const h=make({...settings,...opts});
            h.ctx.modelRegistry.find=(provider,model)=>models.get(provider+"/"+model);
            return h;
        };
        const sheet={schema:"azhou-cast.roles.v2",roles:[{id:"reviewer",transport:"text",route:selection,effort:"off"},role]};
        const bytes=JSON.stringify(sheet),hash=createHash("sha256").update(bytes).digest("hex");
        writeFileSync(file,bytes);
        const h=makeJudge();
        const old=make({flag:"",roleFlag:"reviewer="+selection,cwd});
        await old.check();assert.match(old.notices.at(-1)[0],/Route eligible/);assert.equal(old.requests.length,0);
        await h.check();
        assert.match(h.notices.at(-1)[0], /judge\/judge-model/);
        assert.ok(h.notices.at(-1)[0].includes(hash));
        assert.doesNotMatch(h.notices.at(-1)[0],/127\.0\.0\.1/);
        assert.equal(h.requests.length,0);
        const sources=[{name:"rubric.json",text:JSON.stringify(["a","b","c"].map(id=>({id,description:id})))},
            {name:"candidate-a.txt",text:"A result"},{name:"candidate-b.txt",text:"B result"}];
        const approval={roleSheetSha256:hash,judgeRoute:judge.route,maxRequests:4,sources};
        for(const payload of [{...approval,roleSheetSha256:"0".repeat(64)},{...approval,judgeRoute:same.route},
            {...approval,maxRequests:5},{...approval,sources:sources.slice(1)},{...approval,extra:true}]){
            await h.judgeDispatch(JSON.stringify(payload));await h.flush();
            assert.match(h.notices.at(-1)[0],/handoff/);
            assert.equal(h.requests.length,0);
        }
        await h.dispatch();await h.flush();
        assert.match(h.notices.at(-1)[0],/handoff/);assert.equal(h.requests.length,0);
        for(const candidate of [{...sheet,schema:"azhou-cast.roles.v1"},{...sheet,roles:[role,role]},
            {...sheet,roles:[{...role,pool:[{...judge,effort:"high"}]}]}]){
            writeFileSync(file,JSON.stringify(candidate));
            const blocked=makeJudge();
            await blocked.check();
            assert.doesNotMatch(blocked.notices.at(-1)[0],/Route eligible/);
            assert.equal(blocked.requests.length,0);
        }
        for(const ambiguous of [bytes.replace('"schema":','"schema":"azhou-cast.roles.v1","schema":'),
            bytes.replace('"id":"native-cross-judge"','"id":"ignored","i\\u0064":"native-cross-judge"')]){
            writeFileSync(file,ambiguous);
            const blocked=makeJudge();await blocked.check();
            assert.doesNotMatch(blocked.notices.at(-1)[0],/Route eligible/);
            assert.equal(blocked.requests.length,0);
        }
        writeFileSync(file,bytes);
        await h.judgeDispatch(JSON.stringify(approval).replace('"maxRequests":4','"maxRequests":7,"maxRequests":4'));
        assert.match(h.notices.at(-1)[0],/handoff/);
        assert.equal(h.requests.length,0);
        writeFileSync(file,bytes+" ");
        await h.judgeDispatch(JSON.stringify(approval));await h.flush();
        assert.match(h.notices.at(-1)[0],/handoff/);
        assert.equal(h.requests.length,0);
        for(const opts of [{trusted:false},{flag:selection},{roleFlag:"native-cross-judge="+judge.route},{roleFlag:undefined}]){
            const blocked=makeJudge(opts);await blocked.check();
            assert.doesNotMatch(blocked.notices.at(-1)[0],/Route eligible/);
            await blocked.judgeDispatch(JSON.stringify(approval));await blocked.flush();
            assert.equal(blocked.requests.length,0);
        }
    }finally{rmSync(cwd,{recursive:true,force:true});}
});


test("cross judge strict wire guard permits one exact loopback POST and never follows redirects",async()=>{
    const observed=[];
    const server=createServer((req,res)=>{
        let body="";
        req.on("data",chunk=>body+=chunk);
        req.on("end",()=>{
            observed.push({path:req.url,method:req.method,body:JSON.parse(body||"{}")});
            if(req.url==="/v1/chat/completions"&&observed.length===2){
                res.writeHead(307,{Location:"/redirect-target"});res.end();return;
            }
            res.writeHead(200,{"Content-Type":"application/json"});res.end("{}");
        });
    });
    await new Promise(resolve=>server.listen(0,"127.0.0.1",resolve));
    try {
        const baseUrl="http://127.0.0.1:"+server.address().port+"/v1",model={api:"openai-completions",id:"review-model",baseUrl};
        const url=baseUrl+"/chat/completions";
        const request=(post={model:model.id,max_tokens:600})=>({method:"POST",body:JSON.stringify(post)});
        assert.equal(strictCrossJudgeEndpoint(model),true);
        for(const bad of [{...model,baseUrl:baseUrl.replace("127.0.0.1","localhost")},{...model,baseUrl:baseUrl+"/../secret"},
            {...model,api:"pi-virtual"},{...model,api:"anthropic-messages"},{...model,baseUrl:"https://example.com/v1"}])
            assert.equal(strictCrossJudgeEndpoint(bad),false);
        let armed=true;
        const hook=strictCrossJudgeRequestOptions(model,()=>armed).fetch;
        for(const [target,options] of [[url+"?q=1",request()],[url+"/bad",request()],[url,request({model:"different",max_tokens:600})],
            [url,request({model:model.id,max_tokens:600,models:["alternate"]})],[url,request({model:model.id,max_tokens:600,fallbacks:["alternate"]})], [url,request({model:model.id})],[url,request({model:model.id,max_tokens:601})],
            [url,request({model:model.id,max_tokens:600,max_completion_tokens:600})],[url,{method:"GET"}]])
            await assert.rejects(hook(target,options));
        assert.equal(observed.length,0);
        armed=false;await assert.rejects(hook(url,request()));assert.equal(observed.length,0);
        armed=true;assert.equal((await hook(url,request())).status,200);
        await assert.rejects(hook(url,request()));assert.equal(observed.length,1);
        const redirected=strictCrossJudgeRequestOptions(model,()=>true).fetch;
        await assert.rejects(redirected(url,request()));assert.equal(observed.length,2);
        await assert.rejects(redirected(url,request()));assert.equal(observed.length,2);
        assert.ok(observed.every(row=>row.path==="/v1/chat/completions"&&row.method==="POST"&&row.body.model===model.id));
        let checks=0;
        const revoked=strictCrossJudgeRequestOptions(model,()=>++checks===1).fetch;
        await assert.rejects(revoked(url,request()));assert.equal(observed.length,2);
        const completion=strictCrossJudgeRequestOptions(model,()=>true).fetch;
        assert.equal((await completion(url,request({model:model.id,max_completion_tokens:600}))).status,200);
        const glm={api:"anthropic-messages",id:"GLM-5.3-Flash",baseUrl},messages=baseUrl+"/v1/messages";
        const glmHook=strictCrossJudgeRequestOptions(glm,()=>true).fetch;
        await assert.rejects(glmHook(messages,request({model:glm.id,max_completion_tokens:600})));
        await assert.rejects(glmHook(messages,request({model:glm.id,max_tokens:601})));
        assert.equal(observed.length,3);
        assert.equal((await glmHook(messages,request({model:glm.id,max_tokens:600}))).status,200);
        assert.equal(observed.length,4);
        assert.equal(observed.at(-1).body.max_tokens,600);
    }finally{await new Promise(resolve=>server.close(resolve));}
});
