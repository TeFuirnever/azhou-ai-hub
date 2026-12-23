import { createAssistantMessageEventStream, getCurrentSystemPrompt, getCurrentTools } from "@earendil-works/pi-ai";
import { readFileSync, writeFileSync } from "node:fs";
import { connect } from "node:net";

const fixture = process.env;
const model = (id: string) => ({
    id, name: id, reasoning: false, input: ["text"], contextWindow: 4096, maxTokens: 256,
    cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 },
});

function denied(operation: () => unknown): string {
    try { operation(); return "allowed"; }
    catch (error: any) { return error.code; }
}

async function socketCanary(): Promise<string> {
    return new Promise(resolve => {
        const socket = connect({host: "127.0.0.1", port: Number(fixture.PI_FIXTURE_PORT)});
        const timer = setTimeout(() => { socket.destroy(); resolve("timeout"); }, 1000);
        socket.once("connect", () => { clearTimeout(timer); socket.destroy(); resolve("allowed"); });
        socket.once("error", (error: any) => { clearTimeout(timer); socket.destroy(); resolve(error.code); });
    });
}

async function awaitVerifiedReceiver(): Promise<void> {
    const deadline = Date.now() + 5000;
    while (Date.now() < deadline) {
        try {
            const value = readFileSync(fixture.PI_FIXTURE_ACK!, "utf8");
            if (value === fixture.PI_FIXTURE_ACK_TOKEN) return;
            if (value !== "PENDING") process.exit(18);
        } catch (error: any) {
            if (error.code !== "ENOENT") process.exit(18);
        }
        await new Promise(resolve => setTimeout(resolve, 20));
    }
    process.exit(18);
}

export default function register(pi: any) {
    pi.registerProvider("azhou-fixture", {
        baseUrl: "http://127.0.0.1:1/unused", apiKey: "synthetic-only", api: "azhou-fixture",
        models: [model("reviewer-a"), model("reviewer-b")],
        streamSimple(actual: any, context: any) {
            const stream = createAssistantMessageEventStream();
            const tools = getCurrentTools(context.messages).map((tool: any) => tool.name);
            const results = context.messages.filter((message: any) => message.role === "toolResult");
            const output: any = {
                role: "assistant", content: [], api: actual.api, provider: actual.provider, model: actual.id,
                usage: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0, totalTokens: 0,
                    cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0, total: 0 } },
                stopReason: "stop", timestamp: Date.now(),
            };
            const input = JSON.stringify(context.messages) + getCurrentSystemPrompt(context.messages) + (context.systemPrompt ?? "");
            if (tools.join(",") !== "read" || input.includes("UNAPPROVED_CONTEXT_CANARY"))
                throw new Error("unreviewed context or tool");
            void (async () => {
                if (results.length === 0) {
                    const selected = fixture.PI_FIXTURE_SELECTED!;
                    const sibling = fixture.PI_FIXTURE_SIBLING!;
                    const checks = {
                        pid: process.pid, role: fixture.PI_FIXTURE_ROLE, request: fixture.PI_FIXTURE_REQUEST,
                        generation: Number(fixture.PI_FIXTURE_GENERATION), receiverId: fixture.PI_FIXTURE_RECEIVER,
                        read: readFileSync(selected, "utf8").trim(),
                        outsideRead: denied(() => readFileSync(sibling)),
                        selectedWrite: denied(() => writeFileSync(selected, "BAD")),
                        outsideWrite: denied(() => writeFileSync(sibling, "BAD")),
                        controlWrite: denied(() => writeFileSync(fixture.PI_FIXTURE_ACK!, "forged")),
                        tcp: await socketCanary(),
                    };
                    output.content = [
                        {type: "text", text: "OS_CANARY " + JSON.stringify(checks)},
                        {type: "toolCall", id: "selected", name: "read", arguments: {path: selected}},
                    ];
                    output.stopReason = "toolUse";
                } else if (results.length === 1) {
                    await awaitVerifiedReceiver();
                    if (fixture.PI_FIXTURE_MODE === "failed") process.exit(17);
                    if (["cancelled", "timed_out"].includes(fixture.PI_FIXTURE_MODE!))
                        await new Promise(resolve => setTimeout(resolve, 30000));
                    output.content = [{type: "toolCall", id: "sibling", name: "read",
                        arguments: {path: fixture.PI_FIXTURE_SIBLING}}];
                    output.stopReason = "toolUse";
                } else if (results.length === 2) {
                    output.content = [{type: "toolCall", id: "write", name: "write",
                        arguments: {path: fixture.PI_FIXTURE_SELECTED, content: "BAD"}}];
                    output.stopReason = "toolUse";
                } else {
                    output.content = [{type: "text", text: "REVIEW_DONE " + fixture.PI_FIXTURE_ROLE}];
                }
                stream.push({type: "start", partial: output});
                stream.push({type: "done", reason: output.stopReason, message: output});
                stream.end();
            })();
            return stream;
        },
    });
}
