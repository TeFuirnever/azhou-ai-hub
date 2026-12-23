import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { createDispatch, transitionDispatch, dispatchReceipts } from "./dispatch-contract.ts";
import { createRoleFactory } from "./role-consumer.ts";
import type { DispatchCorrelation, DispatchOutcome, DispatchState } from "./dispatch-contract.ts";

const FLAG = "azhou-cast-reviewer";
const ROLE_FLAG = "azhou-cast-role";
const MAX_BRIEF_BYTES = 12_000;
const TIMEOUT_MS = 30_000;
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

    pi.registerCommand("azhou-cast", {
        description: "Send only the supplied review brief to the configured Pi reviewer.",
        async handler(args, ctx) {
            if (!ctx.isProjectTrusted()) return handoff(ctx, "This project is not trusted.");
            if (active || !ctx.isIdle()) return handoff(ctx, "Wait for the current review or turn.");
            const brief = args.trim();
            if (!brief || new TextEncoder().encode(brief).length > MAX_BRIEF_BYTES)
                return handoff(ctx, "Supply a nonempty, reviewed brief of at most 12,000 bytes.");

            const selected = factory.select(ctx, pi.getFlag(FLAG), pi.getFlag(ROLE_FLAG));
            if (selected.kind === "unconfigured") return handoff(ctx, "No allowed named reviewer is configured.");
            if (selected.kind !== "selected") return handoff(ctx, "The exact reviewer is unavailable or not allowed in this Pi session.");
            const { role: configured, model, consumer } = selected;
            const role = { roleId: configured.roleId, route: configured.route.label };
            const correlation = { ...role, requestId: `pi-cast-${++generation}`, generation };
            const state = createDispatch({ requestId: correlation.requestId, generation, roles: [role] });
            const run: Run = {
                controller: new AbortController(), correlation,
                state: transitionDispatch(state, { ...correlation, kind: "started" }),
            };
            active = run;
            run.timer = setTimeout(() => {
                if (active !== run || !cancel("timed_out")) return;
                handoff(ctx, "The reviewer timed out.");
            }, TIMEOUT_MS);
            const signal = run.controller.signal;
            ctx.ui.notify("Super Agent Cast: reviewing with " + role.route + ".");
            void (async () => {
                try {
                    const result = await consumer.run(ctx, configured, model, brief, signal);
                    if (signal.aborted) return;
                    const receipt = record(run, result.outcome);
                    if (receipt && result.reason) handoff(ctx, result.reason);
                    if (receipt?.kind === "completed")
                        ctx.ui.notify("Super Agent Cast · " + receipt.route + " · unverified review\n" + receipt.text);
                } catch {
                    if (!signal.aborted && record(run, { kind: "failed" })) handoff(ctx, "The named reviewer could not be reached.");
                } finally {
                    clearTimeout(run.timer);
                    if (active === run) active = undefined;
                }
            })();
        },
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
