#!/usr/bin/env node
// Optional fixed SessionStart context; the generated hook is disabled by default.
import { realpathSync, statSync } from 'node:fs';
import { isAbsolute } from 'node:path';

const limit = 65536;
let chunks = [];
let size = 0;
let overflow = false;
process.stdin.on('data', chunk => {
  size += chunk.length;
  if (size > limit) {
    overflow = true;
    chunks = [];
  } else if (!overflow) chunks.push(chunk);
});
process.stdin.on('end', () => {
  let output = {};
  try {
    if (overflow || process.env.PSTACK_SESSION_HOOK_DISABLED === '1') throw new Error('disabled');
    const input = JSON.parse(Buffer.concat(chunks).toString('utf8'));
    if (!input || typeof input !== 'object' || input.hookEventName !== 'SessionStart' ||
        typeof input.conversationId !== 'string' ||
        !/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(input.conversationId) ||
        !Array.isArray(input.workspacePaths) || input.workspacePaths.length !== 1 ||
        typeof input.workspacePaths[0] !== 'string' || typeof input.cwd !== 'string' ||
        !isAbsolute(input.cwd) || !isAbsolute(input.workspacePaths[0])) throw new Error('unbound');
    const workspace = realpathSync(input.workspacePaths[0]);
    if (!statSync(workspace).isDirectory() || realpathSync(input.cwd) !== workspace) throw new Error('unbound');
    output = { injectSteps: [{ systemMessage: { systemMessage:
      'pstack is available on explicit request. Follow the Antigravity adapter, the user instructions, and the project orchestration rules; do not activate a workflow automatically.' } }] };
  } catch {
    // An unavailable, malformed, or ambiguous host event does not change the session.
  }
  process.stdout.write(JSON.stringify(output) + '\n');
});
