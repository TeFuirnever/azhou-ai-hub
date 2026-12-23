import assert from "node:assert/strict";
import { test } from "node:test";
import { createDispatch, transitionDispatch, dispatchReceipts } from "../plugins/pi/dispatch-contract.ts";

const roles = [
    {roleId:"correctness",route:"fixture/model-a",receiverId:"child-1"},
    {roleId:"quality",route:"fixture/model-b",receiverId:"child-2"}
];
const plan={requestId:"review-1",generation:1,roles};
const event=(index,kind,fields={})=>({...roles[index],requestId:plan.requestId,generation:plan.generation,kind,...fields});

function* permutations(items) {
    if (!items.length) yield [];
    for (let i=0;i<items.length;i++)
        for (const rest of permutations(items.filter((_,j)=>j!==i)))
            yield [items[i],...rest];
}

test("every two-worker interleaving preserves exact receiver and first valid terminal",()=>{
    let count=0;
    for (const order of permutations([
        event(0,"started"),event(0,"completed",{text:"A"}),event(0,"cancelled"),
        event(1,"started"),event(1,"completed",{text:"B"}),event(1,"timed_out")
    ])) {
        let state=createDispatch(plan);
        const oracle=new Map(roles.map(r=>[r.roleId,{phase:"pending"}]));
        for (const e of order) {
            const before=state;
            const injected={...e,receiverId:"foreign-receiver"};
            assert.equal(transitionDispatch(state,injected),before);
            assert.equal(transitionDispatch(state,{...e,generation:2}),before);
            const slot=oracle.get(e.roleId);
            if (slot.phase!=="terminal") {
                if (e.kind==="started"&&slot.phase==="pending") slot.phase="running";
                if ((e.kind==="completed"&&slot.phase==="running")||["cancelled","timed_out"].includes(e.kind)) {
                    slot.phase="terminal";slot.receipt=e;
                }
            }
            state=transitionDispatch(state,e);
            const expected=roles.map(r=>oracle.get(r.roleId).receipt).filter(Boolean);
            assert.deepEqual(dispatchReceipts(state),expected);
        }
        count++;
    }
    assert.equal(count,720);
});
