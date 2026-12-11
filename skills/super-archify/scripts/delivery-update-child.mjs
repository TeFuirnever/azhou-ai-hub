#!/usr/bin/env node

import os from 'node:os';
import path from 'node:path';

import { checkForUpdate } from './check-update.mjs';




const FAILURE_RECORD_RESERVE_MS = 150;
const REFRESH_RECORD_RESERVE_MS = 1_000;
const deadlineArgument = /^\d{1,30}$/;
const [waitArgument, refreshArgument = waitArgument] = process.argv.slice(2);
if (!deadlineArgument.test(waitArgument || '') || !deadlineArgument.test(refreshArgument)) process.exit(1);
const waitDeadline = BigInt(waitArgument);
const refreshDeadline = BigInt(refreshArgument) > waitDeadline ? BigInt(refreshArgument) : waitDeadline;
const remainingMs = Number(refreshDeadline - process.hrtime.bigint()) / 1_000_000;
if (remainingMs <= 0) process.exit(1);
const deadlineTimer = setTimeout(() => process.kill(process.pid, 'SIGKILL'), remainingMs);
deadlineTimer.unref();





const msToNs = (milliseconds) => BigInt(milliseconds) * 1_000_000n;
const waitFetchDeadline = waitDeadline - msToNs(FAILURE_RECORD_RESERVE_MS);
const refreshFetchDeadline = refreshDeadline - msToNs(REFRESH_RECORD_RESERVE_MS);
const fetchDeadlineNs = refreshFetchDeadline > waitFetchDeadline ? refreshFetchDeadline : waitFetchDeadline;


process.stdout.on('error', () => {});
function emit(phase, result) {
  try {
    process.stdout.write(`${JSON.stringify({ phase, result })}\n`);
  } catch {

  }
}





const releasePath = process.env.ARCHIFY_UPDATE_RELEASE_PATH
  ? path.resolve(process.env.ARCHIFY_UPDATE_RELEASE_PATH) : undefined;
const cacheDirectory = process.env.ARCHIFY_UPDATE_CACHE_DIRECTORY
  ? path.resolve(process.env.ARCHIFY_UPDATE_CACHE_DIRECTORY) : undefined;
try {
  process.chdir(os.tmpdir());
} catch {

}

const result = await checkForUpdate({
  ...(releasePath ? { releasePath } : {}),
  ...(cacheDirectory ? { cacheDirectory } : {}),
  timeoutMs: Math.max(1, Math.floor(Number(fetchDeadlineNs - process.hrtime.bigint()) / 1_000_000)),
  // Recompute the remaining fetch budget after cache preparation, so that
  // startup work cannot consume the failure-recording reserve unnoticed.
  fetchDeadlineNs,

  onNetworkCheck: (known) => { if (known) emit('pending', known); },
});
emit('final', result);
