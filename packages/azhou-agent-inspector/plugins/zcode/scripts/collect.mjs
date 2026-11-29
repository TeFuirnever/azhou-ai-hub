#!/usr/bin/env node

import { snapshot, watch, formatSnapshot, formatWatch } from "./lib/collect-core.mjs";

const args = process.argv.slice(2);
const json = args.includes("--json");
const watchIdx = args.indexOf("--watch");
const seconds = watchIdx !== -1 ? Number(args[watchIdx + 1]) || 5 : null;

try {
  const data = seconds ? await watch(seconds) : await snapshot();
  if (json) {
    console.log(JSON.stringify(data, null, 2));
  } else {
    console.log(seconds ? formatWatch(data) : formatSnapshot(data));
  }
} catch (err) {
  console.error(`[azhou-agent-inspector] 采集失败: ${err.message}`);
  process.exit(1);
}
