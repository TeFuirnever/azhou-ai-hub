import { randomUUID } from "node:crypto";
import { isAbsolute } from "node:path";
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { createDispatch, transitionDispatch, dispatchReceipts } from "./dispatch-contract.ts";
import { createRoleFactory } from "./role-consumer.ts";
import type { NativeLaunchPins, RoleInvocation, RoleTransport, JudgeApproval } from "./role-consumer.ts";
import { NATIVE_REVIEW_TIMEOUT_MS, validateNativeBuilderRequest, validateNativeRequest } from "./native-reviewer.ts";
import type { DispatchCorrelation, DispatchOutcome, DispatchState } from "./dispatch-contract.ts";

import { CROSS_JUDGE_BRIEF,prepareCrossJudgeSources,parseUnambiguousJson } from "./cross-judge-contract.mjs";
import { castCopy } from "./cast-copy.ts";

const FLAG = "azhou-cast-reviewer";
const ROLE_FLAG = "azhou-cast-role";
const NATIVE_FLAGS = {
    piPath: "azhou-cast-native-pi", piSha256: "azhou-cast-native-pi-sha256",
    sandboxPath: "azhou-cast-native-sandbox", sandboxSha256: "azhou-cast-native-sandbox-sha256",
} as const;
const MAX_BRIEF_BYTES = 12_000;
const TEXT_TIMEOUT_MS = 30_000;
const NATIVE_TIMEOUT_MS = NATIVE_REVIEW_TIMEOUT_MS + 5_000;
type Run = {
    controller: AbortController;
    timer?: ReturnType<typeof setTimeout>;
    correlation: DispatchCorrelation;
    state: DispatchState;
};


export default function activate(pi: ExtensionAPI): void {
    const factory = createRoleFactory();
    const copy = castCopy();
    let active: Run | undefined;
    let generation = 0;

    function record(run: Run, outcome: DispatchOutcome, route = run.correlation.route) {
        if (active !== run) return undefined;
        const next = transitionDispatch(run.state, { ...run.correlation, route, ...outcome });
        if (next === run.state) return undefined;
        run.state = next;
        return dispatchReceipts(next)[0];
    }

    function cancel(kind: "cancelled" | "timed_out" = "cancelled"): boolean {
        if (!active || active.controller.signal.aborted || !record(active, { kind })) return false;
        active.controller.abort();
        return true;
    }

    function handoff(ctx: ExtensionContext, reason: string) {
        ctx.ui.notify(copy.handoff + reason, "warning");
    }

    pi.registerFlag(FLAG, {
        type: "string",
        description: copy.reviewerFlag,
    });

    pi.registerFlag(ROLE_FLAG, {
        type: "string",
        description: copy.roleFlag,
    });

    for (const [key, flag] of Object.entries(NATIVE_FLAGS))
        pi.registerFlag(flag, {type: "string", description: copy.nativeFlag(key)});

    function nativeLaunchPins(): NativeLaunchPins | undefined {
        const piPath = pi.getFlag(NATIVE_FLAGS.piPath), piSha256 = pi.getFlag(NATIVE_FLAGS.piSha256);
        const sandboxPath = pi.getFlag(NATIVE_FLAGS.sandboxPath), sandboxSha256 = pi.getFlag(NATIVE_FLAGS.sandboxSha256);
        if (typeof piPath !== "string" || !isAbsolute(piPath) || typeof sandboxPath !== "string" || !isAbsolute(sandboxPath) ||
            typeof piSha256 !== "string" || !/^[0-9a-f]{64}$/.test(piSha256) ||
            typeof sandboxSha256 !== "string" || !/^[0-9a-f]{64}$/.test(sandboxSha256)) return undefined;
        return {piPath, piSha256, sandboxPath, sandboxSha256};
    }

    async function requestRole(kind: RoleTransport, args: string, ctx: ExtensionContext) {
        const isBuild = kind === "native-build";
        const isExplain = kind === "native-explain";
        const isJudge = kind === "native-judge";
        const roleName = copy.roles[isBuild ? "builder" : isExplain ? "explainer" : isJudge ? "judge" : "reviewer"];
        const isNative = kind !== "text";
        if (!ctx.isProjectTrusted()) return handoff(ctx, copy.untrusted);
        if (active || !ctx.isIdle()) return handoff(ctx, copy.wait);
        const native = isNative ? nativeLaunchPins() : undefined;
        if (isNative && !native) return handoff(ctx, copy.launchPins);
        let input: unknown = {brief: args.trim(), sources: []};
        if (isNative) {
            try {
                if (new TextEncoder().encode(args).length > 100_000) throw new Error("input too large");
                input = isJudge ? parseUnambiguousJson(args) : JSON.parse(args);
                if (isJudge) {
                    if(!input||typeof input!=="object"||Array.isArray(input)||Object.keys(input).length!==4||
                        !["roleSheetSha256","judgeRoute","maxRequests","sources"].every(key=>Object.hasOwn(input as object,key)))
                        throw Error("judge fields");
                } else if (!input || typeof input !== "object" || Array.isArray(input) ||
                    Object.keys(input).length !== (isBuild ? 3 : 2) || !Object.hasOwn(input,"brief") || !Object.hasOwn(input,"sources") ||
                    (isBuild && !Object.hasOwn(input,"outputs"))) throw new Error("input fields");
            } catch {
                return handoff(ctx, isJudge ? copy.judgeInput : copy.input(isBuild));
            }
        }
        const brief = isJudge ? CROSS_JUDGE_BRIEF : (input as {brief?:unknown}).brief;
        if (typeof brief !== "string" || !brief.trim() || new TextEncoder().encode(brief).length > MAX_BRIEF_BYTES)
            return handoff(ctx, copy.invalidBrief);
        const selected = factory.select(ctx, pi.getFlag(FLAG), pi.getFlag(ROLE_FLAG), kind);
        if (selected.kind === "unconfigured") return handoff(ctx, copy.unconfigured(roleName));
        if (selected.kind !== "selected") return handoff(ctx, copy.unavailable(roleName));
        const { role: configured, model, consumer } = selected;
        const role = { roleId: configured.roleId, route: configured.route.label,
            ...(isNative ? {receiverId: randomUUID()} : {}) };
        const correlation = { ...role, requestId: `pi-cast-${++generation}`, generation };
        let invocation: RoleInvocation;
        if (isJudge) {
            if(configured.transport!=="native-judge")return handoff(ctx,copy.judgeInput);
            const approval=input as JudgeApproval & {sources?:unknown};
            const sources=prepareCrossJudgeSources(approval.sources);
            if(!sources||approval.roleSheetSha256!==configured.sheetSha256||approval.judgeRoute!==role.route||
                approval.maxRequests!==4||!validateNativeRequest({...correlation,brief,sources}))
                return handoff(ctx,copy.judgeInput);
            invocation={correlation,brief,sources,native,judge:{
                roleSheetSha256:approval.roleSheetSha256,judgeRoute:approval.judgeRoute,maxRequests:approval.maxRequests}};
        } else if (isBuild) {
            const request = {...correlation, brief, sources:(input as {sources:unknown}).sources, outputs:(input as {outputs:unknown}).outputs};
            if (!validateNativeBuilderRequest(request)) return handoff(ctx, copy.builderLimits);
            invocation = { correlation, brief, sources:request.sources, outputs:request.outputs, native };
        } else if (isNative) {
            const request = {...correlation, brief, sources: (input as {sources:unknown}).sources};
            if (!validateNativeRequest(request)) return handoff(ctx, copy.snapshotLimits(roleName));
            invocation = { correlation, brief, sources: request.sources, native };
        } else {
            invocation = { correlation, brief, sources: [] };
        }
        const state = createDispatch({ requestId: correlation.requestId, generation, roles: [role] });
        const run: Run = {
            controller: new AbortController(), correlation,
            state: transitionDispatch(state, { ...correlation, kind: "started" }),
        };
        active = run;
        run.timer = setTimeout(() => {
            if (active !== run || !cancel("timed_out")) return;
            handoff(ctx, copy.timeout(roleName));
        }, isNative ? NATIVE_TIMEOUT_MS : TEXT_TIMEOUT_MS);
        const signal = run.controller.signal;
        ctx.ui.notify(copy.progress(kind, role.route));
        void (async () => {
            try {
                const result = await consumer.run(ctx, configured, model, invocation, signal);
                if (signal.aborted) return;
                const receipt = record(run, isJudge && result.outcome.kind==="completed" && !result.judge ?
                    {kind:"handoff",failureCode:"invalid_response"} : result.outcome);
                if (receipt && receipt.kind!=="completed") {
                    handoff(ctx,receipt.kind==="cancelled"?copy.cancelled:receipt.kind==="timed_out"?copy.timedOut:copy.failure(("failureCode" in receipt?receipt.failureCode:undefined)??"transport_failure"));
                }
                if (receipt?.kind === "completed") {
                    if (!isJudge) ctx.ui.notify("Super Agent Cast · " + receipt.route + " · " + copy.completed[kind] + "\n" + receipt.text);
                    if (isJudge && result.judge) {
                        const {aggregate,grades,snapshotHashes,roleSheetSha256,declaredVendor}=result.judge;
                        ctx.ui.notify(copy.judgeResult+"\n"+JSON.stringify({
                            requestId:receipt.requestId,generation:receipt.generation,roleId:receipt.roleId,
                            receiverId:receipt.receiverId,route:receipt.route,declaredVendor,roleSheetSha256,snapshotHashes,...aggregate,grades}));
                    }
                    if (isBuild && result.artifacts) {
                        const artifacts = JSON.stringify({requestId:receipt.requestId,generation:receipt.generation,roleId:receipt.roleId,receiverId:receipt.receiverId,route:receipt.route,artifacts:result.artifacts})
                            .replace(/[\u007f-\u009f\u202a-\u202e\u2066-\u2069]/g, c => "\\u" + c.charCodeAt(0).toString(16).padStart(4,"0"));
                        ctx.ui.notify(copy.artifactPreview + "\n" + artifacts);
                    }
                }
            } catch {
                if (!signal.aborted && record(run, { kind: "failed",failureCode:"transport_failure" })) handoff(ctx, copy.failure("transport_failure"));
            } finally {
                clearTimeout(run.timer);
                if (active === run) active = undefined;
            }
        })();
    }

    pi.registerCommand("azhou-cast", {
        description: copy.commands.text,
        handler: (args, ctx) => requestRole("text",args,ctx),
    });
    pi.registerCommand("azhou-cast-native", {
        description: copy.commands.native,
        handler: (args, ctx) => requestRole("native",args,ctx),
    });

    pi.registerCommand("azhou-cast-build", {
        description: copy.commands["native-build"],
        handler: (args, ctx) => requestRole("native-build",args,ctx),
    });

    pi.registerCommand("azhou-cast-explain", {
        description: copy.commands["native-explain"],
        handler: (args, ctx) => requestRole("native-explain",args,ctx),
    });
    pi.registerCommand("azhou-cast-cross-judge", {
        description: copy.commands["native-judge"],
        handler: (args,ctx)=>requestRole("native-judge",args,ctx),
    });
    pi.registerCommand("azhou-cast-cancel", {
        description: copy.commands.cancel,
        async handler(_args, ctx) {
            if (cancel()) handoff(ctx, copy.cancelled);
        },
    });
    pi.registerCommand("azhou-cast-check", {
        description: copy.commands.check,
        async handler(args, ctx) {
            if (args.trim()) return ctx.ui.notify(copy.checkArgs, "warning");
            const result = factory.inspect(ctx, pi.getFlag(FLAG), pi.getFlag(ROLE_FLAG));
            if (result.kind === "unconfigured") return ctx.ui.notify(copy.checkUnconfigured, "warning");
            if (result.kind === "unavailable") return ctx.ui.notify(copy.checkUnavailable, "warning");
            const { roleId, transport, route } = result.role;
            if(result.role.transport==="native-judge"){
                const {row,parent}=result.role.selection;
                ctx.ui.notify(copy.judgeEligible(route.label,parent.vendor,row.vendor,row.api,result.role.sheetSha256));
            }else ctx.ui.notify(copy.eligible(roleId, transport, route.label));
        },
    });
    pi.on("session_before_switch", () => { cancel(); });
    pi.on("session_before_fork", () => { cancel(); });
    pi.on("session_before_tree", () => { cancel(); });
    pi.on("session_shutdown", () => { cancel(); });
}
