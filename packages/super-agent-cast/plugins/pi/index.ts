import { randomUUID } from "node:crypto";
import { isAbsolute } from "node:path";
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { createDispatch, transitionDispatch, dispatchReceipts } from "./dispatch-contract.ts";
import { createRoleFactory } from "./role-consumer.ts";
import type { NativeLaunchPins, RoleInvocation } from "./role-consumer.ts";
import { NATIVE_REVIEW_TIMEOUT_MS, validateNativeRequest } from "./native-reviewer.ts";
import type { DispatchCorrelation, DispatchOutcome, DispatchState } from "./dispatch-contract.ts";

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
        pi.registerFlag(flag, {type: "string", description: "Explicit reviewed native reviewer " + key + "."});

    function nativeLaunchPins(): NativeLaunchPins | undefined {
        const piPath = pi.getFlag(NATIVE_FLAGS.piPath), piSha256 = pi.getFlag(NATIVE_FLAGS.piSha256);
        const sandboxPath = pi.getFlag(NATIVE_FLAGS.sandboxPath), sandboxSha256 = pi.getFlag(NATIVE_FLAGS.sandboxSha256);
        if (typeof piPath !== "string" || !isAbsolute(piPath) || typeof sandboxPath !== "string" || !isAbsolute(sandboxPath) ||
            typeof piSha256 !== "string" || !/^[0-9a-f]{64}$/.test(piSha256) ||
            typeof sandboxSha256 !== "string" || !/^[0-9a-f]{64}$/.test(sandboxSha256)) return undefined;
        return {piPath, piSha256, sandboxPath, sandboxSha256};
    }

    async function requestReview(kind: "text" | "native", args: string, ctx: ExtensionContext) {
        if (!ctx.isProjectTrusted()) return handoff(ctx, "This project is not trusted.");
        if (active || !ctx.isIdle()) return handoff(ctx, "Wait for the current review or turn.");
        const native = kind === "native" ? nativeLaunchPins() : undefined;
        if (kind === "native" && !native) return handoff(ctx, "Provide explicit reviewed native launcher paths and hashes.");
        let input: unknown = {brief: args.trim(), sources: []};
        if (kind === "native") {
            try {
                if (new TextEncoder().encode(args).length > 100_000) throw new Error("input too large");
                input = JSON.parse(args);
                if (!input || typeof input !== "object" || Array.isArray(input) ||
                    Object.keys(input).length !== 2 || !Object.hasOwn(input,"brief") || !Object.hasOwn(input,"sources")) throw new Error("input fields");
            } catch {
                return handoff(ctx, "Provide reviewed inline JSON with brief and sources only.");
            }
        }
        const brief = (input as {brief?:unknown}).brief;
        if (typeof brief !== "string" || !brief.trim() || new TextEncoder().encode(brief).length > MAX_BRIEF_BYTES)
            return handoff(ctx, "Supply a nonempty, reviewed brief of at most 12,000 bytes.");
        const selected = factory.select(ctx, pi.getFlag(FLAG), pi.getFlag(ROLE_FLAG), kind);
        if (selected.kind === "unconfigured") return handoff(ctx, "No allowed named reviewer is configured.");
        if (selected.kind !== "selected") return handoff(ctx, "The exact reviewer is unavailable or not allowed in this Pi session.");
        const { role: configured, model, consumer } = selected;
        const role = { roleId: configured.roleId, route: configured.route.label,
            ...(kind === "native" ? {receiverId: randomUUID()} : {}) };
        const correlation = { ...role, requestId: `pi-cast-${++generation}`, generation };
        let invocation: RoleInvocation;
        if (kind === "native") {
            const request = {...correlation, brief, sources: (input as {sources:unknown}).sources};
            if (!validateNativeRequest(request)) return handoff(ctx, "The reviewed snapshots violate native reviewer limits.");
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
            handoff(ctx, "The reviewer timed out.");
        }, kind === "native" ? NATIVE_TIMEOUT_MS : TEXT_TIMEOUT_MS);
        const signal = run.controller.signal;
        ctx.ui.notify("Super Agent Cast: reviewing with " + role.route + ".");
        void (async () => {
            try {
                const result = await consumer.run(ctx, configured, model, invocation, signal);
                if (signal.aborted) return;
                const receipt = record(run, result.outcome);
                if (receipt && result.reason) handoff(ctx, result.reason);
                if (receipt?.kind === "completed")
                    ctx.ui.notify("Super Agent Cast · " + receipt.route + " · " + (kind === "native" ? "isolated native " : "") + "unverified review\n" + receipt.text);
            } catch {
                if (!signal.aborted && record(run, { kind: "failed" })) handoff(ctx, "The named reviewer could not be reached.");
            } finally {
                clearTimeout(run.timer);
                if (active === run) active = undefined;
            }
        })();
    }

    pi.registerCommand("azhou-cast", {
        description: "Send only the supplied review brief to the configured text reviewer.",
        handler: (args, ctx) => requestReview("text",args,ctx),
    });
    pi.registerCommand("azhou-cast-native", {
        description: "Review explicitly approved inline snapshots in an isolated native reviewer.",
        handler: (args, ctx) => requestReview("native",args,ctx),
    });

    pi.registerCommand("azhou-cast-cancel", {
        description: "Abort the current Cast review.",
        async handler(_args, ctx) {
            if (cancel()) handoff(ctx, "The review was cancelled.");
        },
    });
    pi.on("session_before_switch", () => { cancel(); });
    pi.on("session_before_fork", () => { cancel(); });
    pi.on("session_before_tree", () => { cancel(); });
    pi.on("session_shutdown", () => { cancel(); });
}
