import type { ExtensionContext } from "@earendil-works/pi-coding-agent";

export type ExactRoute = Readonly<{ provider: string; model: string; label: string }>;

export function parseExactRoute(value: boolean | string | undefined): ExactRoute | undefined {
    if (typeof value !== "string" || value.length > 180 || /anthropic|claude/i.test(value)) return undefined;
    const split = value.indexOf("/");
    if (split < 1) return undefined;
    const provider = value.slice(0, split);
    const model = value.slice(split + 1);
    if (!/^[A-Za-z\d][A-Za-z\d._-]*$/.test(provider) ||
        !/^[A-Za-z\d][A-Za-z\d._:+/-]*$/.test(model)) return undefined;
    return { provider, model, label: value };
}

type RouteContext = Pick<ExtensionContext, "isProjectTrusted" | "modelRegistry" | "model" | "scopedModels">;

function exactGlmLoopback(modelId:string,baseUrl:string):boolean {
    if (!/^(?:[A-Za-z0-9][A-Za-z0-9._-]*\/)*GLM-5\.3-Flash$/.test(modelId)) return false;
    const literal = /^https?:\/\/(?:127\.0\.0\.1|\[::1\])(?::[1-9][0-9]{0,4})?(\/[A-Za-z0-9._~/-]*)?$/.exec(baseUrl);
    if (!literal || literal[1]?.includes("//")) return false;
    const url = new URL(baseUrl);
    return url.pathname === (literal[1] ?? "/") && !url.username && !url.password && !url.search && !url.hash;
}

function retiredEndpoint(value:string):boolean {
    const host = new URL(value).hostname.toLowerCase().replace(/\.+$/,"");
    return /(?:^|\.)(?:anthropic\.com|claude\.ai)$/.test(host);
}

export function resolveExactRoute(route: ExactRoute, ctx: RouteContext) {
    try {
        if (!ctx.isProjectTrusted()) return undefined;
        const parsed = parseExactRoute(route.label);
        if (!parsed || parsed.provider !== route.provider || parsed.model !== route.model) return undefined;
        const model = ctx.modelRegistry.find(route.provider, route.model);
        if (!model || model.provider !== route.provider || model.id !== route.model ||
            (ctx.model?.provider === route.provider && ctx.model.id === route.model) ||
            model.api === "pi-virtual" || /anthropic|claude/i.test(model.name ?? "") ||
            (model.baseUrl && retiredEndpoint(model.baseUrl)) ||
            (model.api === "anthropic-messages" ? !exactGlmLoopback(model.id,model.baseUrl) :
                /anthropic|claude/i.test(model.api)) ||
            (model.compat && "allowedFallbackModels" in model.compat &&
                model.compat.allowedFallbackModels !== undefined &&
                (!Array.isArray(model.compat.allowedFallbackModels) || model.compat.allowedFallbackModels.length !== 0)) ||
            (ctx.scopedModels.length && !ctx.scopedModels.some(({ model: allowed }) =>
                allowed.provider === route.provider && allowed.id === route.model)) ||
            !ctx.modelRegistry.hasConfiguredAuth(model)) return undefined;
        return model;
    } catch {
        return undefined;
    }
}

export function compatibilityRequestOptions(model:Readonly<{api:string;id:string;baseUrl:string}>):{fetch?:typeof globalThis.fetch} {
    if(model.api !== "anthropic-messages") return {};
    const baseUrl=model.baseUrl;
    const base=new URL(baseUrl);
    const path=base.pathname.replace(/\/$/,"")+"/v1/messages";
    const modelId=model.id;
    let requested=false;
    return {fetch:async(input,init)=>{
        if(requested)throw new Error("Compatibility route request limit");
        const request=new Request(input,{...init,redirect:"error"});
        const url=new URL(request.url);
        if(!exactGlmLoopback(modelId,baseUrl)||url.origin!==base.origin||url.pathname!==path||
            (url.search!==""&&url.search!=="?beta=true")||url.username||url.password||url.hash||
            request.method!=="POST")throw new Error("Compatibility route endpoint changed");
        const payload=await request.clone().json();
        if(!payload||typeof payload!=="object"||payload.model!==modelId||
            (Object.hasOwn(payload,"fallbacks")&&(!Array.isArray(payload.fallbacks)||payload.fallbacks.length!==0)))
            throw new Error("Compatibility route model changed");
        if(requested)throw new Error("Compatibility route request limit");
        requested=true;
        return globalThis.fetch(request);
    }};
}


export function strictCrossJudgeEndpoint(model:Readonly<{api:string;id:string;baseUrl?:string}>):boolean {
    try{
        if(!model.baseUrl)return false;
        if(model.api==="anthropic-messages")return exactGlmLoopback(model.id,model.baseUrl);
        if(model.api!=="openai-completions")return false;
        const literal=/^https?:\/\/(?:127\.0\.0\.1|\[::1\])(?::[1-9][0-9]{0,4})?(\/[A-Za-z0-9._~/-]*)?$/.exec(model.baseUrl);
        if(!literal||literal[1]?.includes("//"))return false;
        const url=new URL(model.baseUrl);
        return url.pathname===(literal[1]??"/")&&!url.username&&!url.password&&!url.search&&!url.hash;
    }catch{return false;}
}
export function strictCrossJudgeRequestOptions(model:Readonly<{api:string;id:string;baseUrl:string}>,approved:()=>boolean):{fetch:typeof globalThis.fetch} {
    if(!strictCrossJudgeEndpoint(model))throw Error("Cross judge endpoint unavailable");
    const base=new URL(model.baseUrl),modelId=model.id,api=model.api;
    const suffix=api==="anthropic-messages"?"/v1/messages":"/chat/completions";
    const path=base.pathname.replace(/\/$/,"")+suffix;
    let requested=false;
    return {fetch:async(input,init)=>{
        if(requested||!approved())throw Error("Cross judge request not approved");
        const request=new Request(input,{...init,redirect:"error"}),url=new URL(request.url);
        if(url.origin!==base.origin||url.pathname!==path||request.method!=="POST"||
            (url.search!==""&&(api!=="anthropic-messages"||url.search!=="?beta=true"))||url.username||url.password||url.hash)
            throw Error("Cross judge request endpoint changed");
        const payload=await request.clone().json();
        if(!payload||typeof payload!=="object"||payload.model!==modelId||
            ["models","provider","route","routing","model_routing"].some(key=>Object.hasOwn(payload,key))||
            (Object.hasOwn(payload,"fallbacks")&&(!Array.isArray(payload.fallbacks)||payload.fallbacks.length!==0)))
            throw Error("Cross judge request model changed");
        const budgetFields=["max_tokens","max_completion_tokens"].filter(key=>Object.hasOwn(payload,key));
        if(budgetFields.length!==1||(api==="anthropic-messages"&&budgetFields[0]!=="max_tokens")||
            payload[budgetFields[0]]!==600)throw Error("Cross judge request budget changed");
        if(requested||!approved())throw Error("Cross judge request not approved");
        requested=true;
        return globalThis.fetch(request);
    }};
}
