import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { cpSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { test } from "node:test";

const inputs = [
  { input: 10_000 },
  { input: 10_000, cached: 0 },
  { input: 10_000, cached: 1 },
  { input: 10_000, cached: 5 },
  { input: 10_000, cached: 10 },
  { input: 10_000, cached: 1236 },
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
  [null, null, null, null, null],
  [null, null, null, 0, null],
  [null, null, null, 0.01, null],
  [null, null, null, 0.05, null],
  [null, null, null, 0.1, null],
  [null, null, null, 12.4, null],
  [62.5, 125, 250, 25, 16.5],
  [0, 0, null, 0, 0],
  [null, null, null, null, null],
  [null, null, null, null, null],
];

const python = process.platform === "win32" ? "python" : "python3";

test("isolated native plugin bundles compute the same performance metrics", async () => {
  const stage = mkdtempSync(join(tmpdir(), "workbench-shared-"));
  try {
    execFileSync(python, [fileURLToPath(new URL("../scripts/build-shared.py", import.meta.url)), "--check"]);
    const loaders = {
      "azhou-agent-inspector": "python", antigravity: "python", zcode: "node", pi: "node",
    };
    for (const [host, loader] of Object.entries(loaders)) {
      const path = join(stage, host);
      cpSync(new URL("../plugins/" + host, import.meta.url), path, { recursive: true });
      let result;
      if (loader === "node") {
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

test("all panel-based Workbench plugins bundle the azhou-workbench skill", () => {
  for (const host of ["azhou-agent-inspector", "antigravity", "zcode"]) {
    const skillUrl = new URL(`../plugins/${host}/skills/azhou-workbench/SKILL.md`, import.meta.url);
    const text = readFileSync(skillUrl, "utf8");
    const lines = text.split(/\r?\n/);
    assert.equal(lines[0], "---", `${host} missing frontmatter start`);
    const end = lines.indexOf("---", 1);
    assert.ok(end > 1, `${host} missing frontmatter end`);
    const frontmatter = lines.slice(1, end).join("\n");
    assert.match(frontmatter, /^name:\s*azhou-workbench\s*$/m, host);
    assert.match(frontmatter, /^description:\s*\S+/m, host);
    const body = lines.slice(end + 1).join("\n");
    if (host === "zcode") assert.match(body, /token-rate\.mjs/);
    else assert.match(body, /session_performance/);
  }
});
