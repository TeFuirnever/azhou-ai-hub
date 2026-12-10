import assert from "node:assert/strict";
import http from "node:http";
import { test } from "node:test";

import { formatWatch, watch } from "../plugins/zcode/scripts/lib/collect-core.mjs";

test("watch returns null instead of NaN when optional metrics are absent", async () => {
  const server = http.createServer((_req, res) => {
    res.writeHead(200, { "content-type": "application/json" });
    res.end(JSON.stringify({ tps: 500 }));
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const { port } = server.address();
  try {
    const result = await watch(2, { TPS_URL: `http://127.0.0.1:${port}/metrics` }, { intervalMs: 0 });
    assert.equal(result.mode, "remote");
    assert.deepEqual(result.tps, { avg: 500, min: 500, max: 500 });
    assert.equal(result.p95avg, null);
    assert.equal(result.p99avg, null);
    assert.equal(result.errorRateAvg, null);
    const report = formatWatch(result);
    assert.doesNotMatch(report, /\bNaN\b/);
    assert.match(report, /p95 均值\s*:\s*- ms/);
    assert.match(report, /p99 均值\s*:\s*- ms/);
    assert.match(report, /错误率均值\s*:\s*- %/);
  } finally {
    await new Promise((resolve) => server.close(resolve));
  }
});

test("watch falls back to demo mode when remote endpoint fails", async () => {
  const server = http.createServer((_req, res) => {
    res.writeHead(503);
    res.end("unavailable");
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const { port } = server.address();
  try {
    const result = await watch(2, { TPS_URL: `http://127.0.0.1:${port}/metrics` }, { intervalMs: 0 });
    assert.match(result.mode, /^demo\(接口不可用\(HTTP 503\),已回退演示数据\)$/);
    assert.equal(result.count, 2);
    assert.ok(Number.isFinite(result.tps.avg));
  } finally {
    await new Promise((resolve) => server.close(resolve));
  }
});
