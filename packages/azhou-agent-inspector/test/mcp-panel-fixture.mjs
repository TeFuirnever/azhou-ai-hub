import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

export function readMcpPanel(plugin, uri) {
  const response = execFileSync(process.env.WORKBENCH_TEST_PYTHON || "python3", ["-B", fileURLToPath(new URL("server.py", plugin))], {
    input: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "resources/read", params: { uri } }) + "\n",
    encoding: "utf8",
  });
  return JSON.parse(response).result.contents[0].text;
}
