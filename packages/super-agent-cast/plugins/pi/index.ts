import { randomUUID } from "node:crypto";
import { isAbsolute } from "node:path";
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { createDispatch, transitionDispatch, dispatchReceipts } from "./dispatch-contract.ts";
import { createRoleFactory } from "./role-consumer.ts";
import type { NativeLaunchPins, RoleInvocation, RoleTransport } from "./role-consumer.ts";
import { NATIVE_REVIEW_TIMEOUT_MS, validateNativeBuilderRequest, validateNativeRequest } from "./native-reviewer.ts";
import type { DispatchCorrelation, DispatchOutcome, DispatchState, DispatchFailureCode } from "./dispatch-contract.ts";

const FLAG = "azhou-cast-reviewer";
const ROLE_FLAG = "azhou-cast-role";
const NATIVE_FLAGS = {
    piPath: "azhou-cast-native-pi", piSha256: "azhou-cast-native-pi-sha256",
    sandboxPath: "azhou-cast-native-sandbox", sandboxSha256: "azhou-cast-native-sandbox-sha256",
} as const;
const MAX_BRIEF_BYTES = 12_000;
const TEXT_TIMEOUT_MS = 30_000;
const NATIVE_TIMEOUT_MS = NATIVE_REVIEW_TIMEOUT_MS + 5_000;
const HANDOFF = "Super Agent Cast: handoff, not completed delegation. ";

const failureText:Record<DispatchFailureCode,string>={
    route_unavailable:"The configured route is no longer available.",
    response_identity_mismatch:"The returned provider or model did not match the selected route.",
    reported_model_mismatch:"The provider reported a different model.",
    provider_error:"The provider did not complete the request.",
    invalid_tool:"The requested tool or its inputs were not allowed.",
    invalid_tool_count:"The explainer did not request exactly one snapshot.",
    invalid_tool_name:"The explainer requested a disallowed tool.",
    invalid_tool_arguments:"The explainer used an invalid snapshot argument shape.",
    invalid_tool_source:"The explainer requested a source that was not approved and unread.",
    invalid_tool_id:"The explainer used an invalid or repeated tool call ID.",
    invalid_tool_stop_reason:"The explainer response included an unexpected tool call.",
    invalid_response:"The response was incomplete or invalid.",
    incomplete_evidence:"The worker did not finish the approved reads or writes.",
    transport_failure:"The isolated transport could not be verified.",
};
function failureNotice(code:DispatchFailureCode):string {
    return failureText[code]+" Reason: "+code+".";
}

type Run = {
    controller: AbortController;
    timer?: ReturnType<typeof setTimeout>;
    correlation: DispatchCorrelation;
    state: DispatchState;
};


export default function activate(pi: ExtensionAPI): void {
    const factory = createRoleFactory();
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
        ctx.ui.notify(HANDOFF + reason, "warning");
    }

    pi.registerFlag(FLAG, {
        type: "string",
        description: "Opt in to one exact provider/model for the explicit /azhou-cast reviewer command.",
    });

    pi.registerFlag(ROLE_FLAG, {
        type: "string",
        description: "Opt in to a project-configured role and exact route (role=provider/model).",
    });

    for (const [key, flag] of Object.entries(NATIVE_FLAGS))
        pi.registerFlag(flag, {type: "string", description: "Explicit reviewed native worker " + key + "."});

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
        const roleName = isBuild ? "builder" : isExplain ? "explainer" : "reviewer";
        const isNative = kind !== "text";
        if (!ctx.isProjectTrusted()) return handoff(ctx, "This project is not trusted.");
        if (active || !ctx.isIdle()) return handoff(ctx, "Wait for the current Cast task or turn.");
        const native = isNative ? nativeLaunchPins() : undefined;
        if (isNative && !native) return handoff(ctx, "Provide explicit reviewed native launcher paths and hashes.");
        let input: unknown = {brief: args.trim(), sources: []};
        if (isNative) {
            try {
                if (new TextEncoder().encode(args).length > 100_000) throw new Error("input too large");
                input = JSON.parse(args);
                if (!input || typeof input !== "object" || Array.isArray(input) ||
                    Object.keys(input).length !== (isBuild ? 3 : 2) || !Object.hasOwn(input,"brief") || !Object.hasOwn(input,"sources") ||
                    (isBuild && !Object.hasOwn(input,"outputs"))) throw new Error("input fields");
            } catch {
                return handoff(ctx, "Provide reviewed inline JSON with " + (isBuild ? "brief, sources and outputs only." : "brief and sources only."));
            }
        }
        const brief = (input as {brief?:unknown}).brief;
        if (typeof brief !== "string" || !brief.trim() || new TextEncoder().encode(brief).length > MAX_BRIEF_BYTES)
            return handoff(ctx, "Supply a nonempty, reviewed brief of at most 12,000 bytes.");
        const selected = factory.select(ctx, pi.getFlag(FLAG), pi.getFlag(ROLE_FLAG), kind);
        if (selected.kind === "unconfigured") return handoff(ctx, "No allowed named " + roleName + " is configured.");
        if (selected.kind !== "selected") return handoff(ctx, "The exact " + roleName + " is unavailable or not allowed in this Pi session.");
        const { role: configured, model, consumer } = selected;
        const role = { roleId: configured.roleId, route: configured.route.label,
            ...(isNative ? {receiverId: randomUUID()} : {}) };
        const correlation = { ...role, requestId: `pi-cast-${++generation}`, generation };
        let invocation: RoleInvocation;
        if (isBuild) {
            const request = {...correlation, brief, sources:(input as {sources:unknown}).sources, outputs:(input as {outputs:unknown}).outputs};
            if (!validateNativeBuilderRequest(request)) return handoff(ctx, "The reviewed sources or outputs violate native builder limits.");
            invocation = { correlation, brief, sources:request.sources, outputs:request.outputs, native };
        } else if (isNative) {
            const request = {...correlation, brief, sources: (input as {sources:unknown}).sources};
            if (!validateNativeRequest(request)) return handoff(ctx, "The reviewed snapshots violate native " + roleName + " limits.");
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
            handoff(ctx, "The " + roleName + " timed out.");
        }, isNative ? NATIVE_TIMEOUT_MS : TEXT_TIMEOUT_MS);
        const signal = run.controller.signal;
        ctx.ui.notify("Super Agent Cast: " + (isBuild ? "building with " : isExplain ? "explaining with " : "reviewing with ") + role.route + ".");
        void (async () => {
            try {
                const result = await consumer.run(ctx, configured, model, invocation, signal);
                if (signal.aborted) return;
                const receipt = record(run, result.outcome);
                if (receipt && receipt.kind!=="completed") {
                    handoff(ctx,receipt.kind==="cancelled"?"The Cast task was cancelled.":receipt.kind==="timed_out"?"The Cast task timed out.":failureNotice(("failureCode" in receipt?receipt.failureCode:undefined)??"transport_failure"));
                }
                if (receipt?.kind === "completed") {
                    ctx.ui.notify("Super Agent Cast · " + receipt.route + " · " + (isBuild ? "isolated native unverified build" : isExplain ? "isolated native unverified explanation" : (isNative ? "isolated native " : "") + "unverified review") + "\n" + receipt.text);
                    if (isBuild && result.artifacts) {
                        const artifacts = JSON.stringify({requestId:receipt.requestId,generation:receipt.generation,roleId:receipt.roleId,receiverId:receipt.receiverId,route:receipt.route,artifacts:result.artifacts})
                            .replace(/[\u007f-\u009f\u202a-\u202e\u2066-\u2069]/g, c => "\\u" + c.charCodeAt(0).toString(16).padStart(4,"0"));
                        ctx.ui.notify("Super Agent Cast · artifact preview (not applied)\n" + artifacts);
                    }
                }
            } catch {
                if (!signal.aborted && record(run, { kind: "failed",failureCode:"transport_failure" })) handoff(ctx, failureNotice("transport_failure"));
            } finally {
                clearTimeout(run.timer);
                if (active === run) active = undefined;
            }
        })();
    }

    pi.registerCommand("azhou-cast", {
        description: "Send only the supplied review brief to the configured text reviewer.",
        handler: (args, ctx) => requestRole("text",args,ctx),
    });
    pi.registerCommand("azhou-cast-native", {
        description: "Review explicitly approved inline snapshots in an isolated native reviewer.",
        handler: (args, ctx) => requestRole("native",args,ctx),
    });

    pi.registerCommand("azhou-cast-build", {
        description: "Build bounded preview artifacts from explicitly approved inline snapshots; never apply them to the project.",
        handler: (args, ctx) => requestRole("native-build",args,ctx),
    });

    pi.registerCommand("azhou-cast-explain", {
        description: "Explain explicitly approved inline snapshots; no repository or history traversal.",
        handler: (args, ctx) => requestRole("native-explain",args,ctx),
    });
    pi.registerCommand("azhou-cast-cancel", {
        description: "Abort the current Cast task.",
        async handler(_args, ctx) {
            if (cancel()) handoff(ctx, "The Cast task was cancelled.");
        },
    });
    pi.registerCommand("azhou-cast-check", {
        description: "Check the explicitly configured Cast role and model route without dispatch.",
        async handler(args, ctx) {
            if (args.trim()) return ctx.ui.notify("Super Agent Cast: /azhou-cast-check takes no arguments.", "warning");
            const result = factory.inspect(ctx, pi.getFlag(FLAG), pi.getFlag(ROLE_FLAG));
            if (result.kind === "unconfigured") return ctx.ui.notify("Super Agent Cast: Route not configured. Check project trust, role sheet and exact selector. No request made.", "warning");
            if (result.kind === "unavailable") return ctx.ui.notify("Super Agent Cast: Route unavailable. Check the exact model, session scope and configured authentication. No request made.", "warning");
            const { roleId, transport, route } = result.role;
            ctx.ui.notify("Super Agent Cast: Route eligible — " + roleId + " (" + transport + "), " + route.label +
                ". No request made; launcher and model execution not checked.");
        },
    });
    pi.on("session_before_switch", () => { cancel(); });
    pi.on("session_before_fork", () => { cancel(); });
    pi.on("session_before_tree", () => { cancel(); });
    pi.on("session_shutdown", () => { cancel(); });
}
