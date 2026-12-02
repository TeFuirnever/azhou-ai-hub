import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { cpSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { test } from "node:test";

const python = process.env.WORKBENCH_TEST_PYTHON || "python3";
const inputs = [
  { output: 25, turn_ms: 400, model_ns: 200_000_000, generated: 25, generation_ms: 100,
    input: 80, cached: 20, context_used: 1_645, context_window: 10_000 },
  { output: 0, turn_ms: 100, model_ns: 100_000_000, generated: 0, generation_ms: 100,
    input: 80, cached: 0, context_used: 0, context_window: 1 },
  { output: 20, turn_ms: 0, input: 10, cached: 11, context_used: 1, context_window: 0 },
  { output: 1e20, turn_ms: 100, generated: true, generation_ms: 50,
    input: "10", cached: 0, context_used: 10, context_window: "unknown" },
];
const keys = ["effectiveTps", "outputTokensPerSecond", "generationTps", "cacheHitPercent", "contextUsagePercent"];
const expected = [
  [62.5, 125, 250, 25, 16.5],
  [0, 0, null, 0, 0],
  [null, null, null, null, null],
  [null, null, null, null, null],
];

test("isolated native plugin bundles compute the same performance metrics", async () => {
  const stage = mkdtempSync(join(tmpdir(), "workbench-shared-"));
  try {
    execFileSync(python, [fileURLToPath(new URL("../scripts/build-shared.py", import.meta.url)), "--check"]);
    for (const host of ["azhou-agent-inspector", "antigravity", "zcode"]) {
      const path = join(stage, host);
      cpSync(new URL("../plugins/" + host, import.meta.url), path, { recursive: true });
      let result;
      if (host === "zcode") {
        const { performance } = await import(pathToFileURL(join(path, "workbench-performance.mjs")));
        result = inputs.map(performance);
      } else {
        const code = "import json, sys; from workbench_performance import performance; print(json.dumps([performance(**x) for x in json.load(sys.stdin)]))";
        result = JSON.parse(execFileSync(python, ["-B", "-c", code], {
          cwd: path, input: JSON.stringify(inputs), encoding: "utf8",
        }));
      }
      assert.deepEqual(result.map(row => keys.map(key => row[key])), expected, host);
    }
  } finally {
    rmSync(stage, { recursive: true, force: true });
  }
});
