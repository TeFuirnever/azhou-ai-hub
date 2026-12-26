import {randomUUID} from "node:crypto";
import {createDispatch,dispatchReceipts,transitionDispatch} from "../../packages/super-agent-cast/plugins/pi/dispatch-contract.ts";
import {prepareCrossJudgeSources,runSelectedCrossJudge,selectCrossJudge} from "../../packages/super-agent-cast/plugins/pi/cross-judge-contract.mjs";

export {selectCrossJudge};
export async function runCrossJudge(ctx,plan,input,pins,signal,transport) {
    const selected=selectCrossJudge(ctx,plan);
    if(!selected||signal.aborted||!prepareCrossJudgeSources(input))return {};
    const correlation=Object.freeze({requestId:randomUUID(),generation:1,roleId:"cross-judge-fixture",receiverId:randomUUID(),route:selected.route.label});
    const state=transitionDispatch(createDispatch({requestId:correlation.requestId,generation:1,roles:[correlation]}),{...correlation,kind:"started"});
    const result=await runSelectedCrossJudge(ctx,selected,input,pins,signal,correlation,transport);
    const [receipt]=dispatchReceipts(transitionDispatch(state,{...result.outcome,...correlation}));
    return {receipt,...(receipt?.kind==="completed"?{aggregate:result.aggregate,grades:result.grades}:{})};
}
