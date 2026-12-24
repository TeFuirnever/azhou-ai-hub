import assert from "node:assert/strict";
import { test } from "node:test";
import { createDispatch, transitionDispatch, dispatchReceipts } from "../plugins/pi/dispatch-contract.ts";

const plan = {
    requestId: "review-1", generation: 1,
    roles: [
        { roleId: "correctness", route: "review-provider/first", receiverId: "native-child-1" },
        { roleId: "quality", route: "review-provider/second" },
    ],
};

const event = (role, kind, fields = {}) => ({
    requestId: plan.requestId, generation: plan.generation, ...plan.roles[role], kind, ...fields,
});

test("completed receipts bind to the exact planned request and roles, in plan order", () => {
    let state = createDispatch(plan);
    state = transitionDispatch(state, event(0, "started"));
    state = transitionDispatch(state, event(1, "started"));
    state = transitionDispatch(state, event(1, "completed", { text: "Quality finding" }));
    state = transitionDispatch(state, event(0, "completed", { text: "Correctness finding" }));
    assert.deepEqual(dispatchReceipts(state).map(({ roleId, receiverId, kind, text }) =>
        ({ roleId, receiverId, kind, text })), [
        { roleId: "correctness", receiverId: "native-child-1", kind: "completed", text: "Correctness finding" },
        { roleId: "quality", receiverId: undefined, kind: "completed", text: "Quality finding" },
    ]);
});

test("wrong request, generation, role, route or receiver never produces a receipt", () => {
    const pending = createDispatch(plan);
    assert.deepEqual(dispatchReceipts(transitionDispatch(pending, event(0, "completed", { text: "early" }))), []);
    const running = transitionDispatch(pending, event(0, "started"));
    for (const fields of [
        { requestId: "other" }, { generation: 2 }, { roleId: "unknown" },
        { route: "review-provider/second" }, { receiverId: "other-child" }, { receiverId: undefined },
        { text: "" }, { text: " ".repeat(20) }, { text: "x".repeat(6001) },
    ]) {
        assert.deepEqual(dispatchReceipts(transitionDispatch(running, event(0, "completed", { text: "forged", ...fields }))), []);
    }
    assert.deepEqual(dispatchReceipts(transitionDispatch(running, event(1, "completed", { text: "other" }))), []);
    const current = transitionDispatch(running, event(0, "completed", { text: "bound" }));
    const duplicate = transitionDispatch(current, event(0, "completed", { text: "replacement" }));
    assert.deepEqual(dispatchReceipts(duplicate).map(receipt => receipt.text), ["bound"]);
});

test("terminal failures and cancellation never turn into completed receipt or overwrite another role", () => {
    for (const kind of ["handoff", "failed", "cancelled", "timed_out"]) {
        let state = createDispatch(plan);
        state = transitionDispatch(state, event(0, "started"));
        state = transitionDispatch(state, event(1, "started"));
        state = transitionDispatch(state, event(1, kind));
        assert.deepEqual(dispatchReceipts(state).map(receipt => receipt.kind), [kind]);
        state = transitionDispatch(state, event(1, "completed", { text: "late" }));
        state = transitionDispatch(state, event(0, "completed", { text: "valid" }));
        assert.deepEqual(dispatchReceipts(state).map(receipt => [receipt.roleId, receipt.kind, receipt.text]), [
            ["correctness", "completed", "valid"], ["quality", kind, undefined],
        ]);
    }
});

test("a newer request rejects the old generation, and an unobserved receiver stays unobserved", () => {
    const nextPlan = { ...plan, generation: 2 };
    let state = createDispatch(nextPlan);
    state = transitionDispatch(state, event(1, "started", { generation: 2 }));
    for (const fields of [{ generation: 1 }, { generation: 2, receiverId: "made-up-child" }]) {
        state = transitionDispatch(state, event(1, "completed", { text: "unbound", ...fields }));
        assert.deepEqual(dispatchReceipts(state), []);
    }
    state = transitionDispatch(state, event(1, "completed", { text: "local request result", generation: 2 }));
    assert.deepEqual(dispatchReceipts(state).map(receipt => [receipt.generation, receipt.receiverId, receipt.text]), [
        [2, undefined, "local request result"],
    ]);
});

test("ambiguous role or observed receiver identities cannot be registered as distinct reviews", () => {
    assert.throws(() => createDispatch({ ...plan, roles: [plan.roles[0], plan.roles[0]] }), /role/);
    assert.throws(() => createDispatch({ ...plan, roles: [plan.roles[0], { ...plan.roles[1], receiverId: plan.roles[0].receiverId }] }), /receiver/);
});

test("failure receipt copies only its allowlisted code and retains first terminal correlation",()=>{
    const running=transitionDispatch(createDispatch(plan),event(0,"started"));
    for(const code of ["provider_error","reported_model_mismatch","invalid_tool","invalid_tool_count","invalid_tool_name","invalid_tool_arguments","invalid_tool_source","invalid_tool_id","invalid_tool_stop_reason"]){
        const terminal=transitionDispatch(running,event(0,"handoff",{failureCode:code,error:"private"}));
        assert.deepEqual(dispatchReceipts(terminal),[event(0,"handoff",{failureCode:code})]);
        assert.equal(transitionDispatch(terminal,event(0,"failed",{failureCode:"transport_failure"})),terminal);
    }
    for(const code of ["https://private","__proto__",null,{message:"private"}]){
        assert.deepEqual(dispatchReceipts(transitionDispatch(running,event(0,"failed",{failureCode:code}))),[event(0,"failed")]);
    }
    for(const kind of ["cancelled","timed_out","completed"]){
        const receipt=dispatchReceipts(transitionDispatch(running,event(0,kind,{text:"ok",failureCode:"provider_error"})))[0];
        assert.equal(receipt.failureCode,undefined);
    }
});
