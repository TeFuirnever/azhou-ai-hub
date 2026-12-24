export const MAX_RESPONSE_CHARS = 6_000;

type RolePlan = Readonly<{ roleId: string; route: string; receiverId?: string }>;
export type DispatchPlan = Readonly<{
    requestId: string;
    generation: number;
    roles: readonly RolePlan[];
}>;
export type DispatchCorrelation = RolePlan & Pick<DispatchPlan, "requestId" | "generation">;

const failureCodes = ["route_unavailable","response_identity_mismatch","reported_model_mismatch","provider_error",
    "invalid_tool","invalid_tool_count","invalid_tool_name","invalid_tool_arguments","invalid_tool_source","invalid_tool_id",
    "invalid_tool_stop_reason","invalid_response","incomplete_evidence","transport_failure"] as const;
export type DispatchFailureCode = typeof failureCodes[number];
export function isDispatchFailureCode(value:unknown):value is DispatchFailureCode {
    return typeof value==="string" && (failureCodes as readonly string[]).includes(value);
}
export type DispatchFailure = Readonly<{kind:"handoff"|"failed";failureCode?:DispatchFailureCode}>;

export type DispatchOutcome = Readonly<{ kind: "completed"; text: string } | {
    kind: "cancelled" | "timed_out";
}> | DispatchFailure;
export type DispatchEvent = DispatchCorrelation & (DispatchOutcome | Readonly<{ kind: "started" }>);
export type DispatchReceipt = DispatchCorrelation & DispatchOutcome;
type RoleState = { correlation: DispatchCorrelation; phase: "pending" | "running" } |
    { correlation: DispatchCorrelation; phase: "terminal"; receipt: DispatchReceipt };
export type DispatchState = Readonly<{
    roleOrder: readonly string[];
    slots: ReadonlyMap<string, RoleState>;
}>;

export function createDispatch(plan: DispatchPlan): DispatchState {
    const slots = new Map<string, RoleState>();
    const receivers = new Set<string>();
    for (const role of plan.roles) {
        if (slots.has(role.roleId)) throw new Error("Duplicate dispatch role");
        if (role.receiverId !== undefined) {
            if (receivers.has(role.receiverId)) throw new Error("Duplicate dispatch receiver");
            receivers.add(role.receiverId);
        }
        slots.set(role.roleId, {
            correlation: { ...role, requestId: plan.requestId, generation: plan.generation }, phase: "pending",
        });
    }
    return { roleOrder: [...slots.keys()], slots };
}

export function transitionDispatch(state: DispatchState, event: DispatchEvent): DispatchState {
    const current = state.slots.get(event.roleId);
    if (!current || current.phase === "terminal") return state;
    const correlation = current.correlation;
    if (correlation.requestId !== event.requestId || correlation.generation !== event.generation ||
        correlation.route !== event.route || correlation.receiverId !== event.receiverId) return state;
    let next: RoleState;
    switch (event.kind) {
        case "started":
            if (current.phase !== "pending") return state;
            next = { correlation, phase: "running" };
            break;
        case "completed":
            if (current.phase !== "running" || typeof event.text !== "string" || !event.text.trim() || event.text.length > MAX_RESPONSE_CHARS) return state;
            next = { correlation, phase: "terminal", receipt: { ...correlation, kind: event.kind, text: event.text } };
            break;
        case "handoff":
        case "failed":
            next = { correlation, phase: "terminal", receipt: { ...correlation, kind: event.kind,
                ...(isDispatchFailureCode(event.failureCode)?{failureCode:event.failureCode}:{}) } };
            break;
        case "cancelled":
        case "timed_out":
            next = { correlation, phase: "terminal", receipt: { ...correlation, kind: event.kind } };
            break;
        default:
            return state;
    }
    const slots = new Map(state.slots);
    slots.set(event.roleId, next);
    return { ...state, slots };
}

export function dispatchReceipts(state: DispatchState): readonly DispatchReceipt[] {
    return state.roleOrder.flatMap((roleId) => {
        const slot = state.slots.get(roleId);
        return slot?.phase === "terminal" ? [slot.receipt] : [];
    });
}
