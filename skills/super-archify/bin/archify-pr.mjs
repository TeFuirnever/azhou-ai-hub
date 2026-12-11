#!/usr/bin/env node
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const input = process.argv.slice(2);
const [command, ...args] = input[0] === 'pr' ? input.slice(1) : input;
const usage = 'usage: super-archify-pr <preflight|validate|build|attach> [options]\nThe attach route always runs a dry-run; it never publishes.';
if (!command || command === '--help' || command === '-h') {
  console.log(usage);
} else if (!['preflight', 'validate', 'build', 'attach'].includes(command) || args.includes('--allow-stale')) {
  const message = 'Use preflight, validate, build or attach with current evidence. The PR entry does not accept --allow-stale.';
  if (args.includes('--json')) {
    console.log(JSON.stringify({ schemaVersion: 1, ok: false, command: 'archify-pr',
      diagnostics: [{ code: 'archify-pr/unsupported-command', severity: 'error', message }] }));
  } else {
    console.error(message + '\n' + usage);
  }
  process.exitCode = 2;
} else {
  const core = fileURLToPath(new URL('./archify.mjs', import.meta.url));
  const flags = command === 'attach' && !args.includes('--dry-run') ? [...args, '--dry-run'] : args;
  const result = spawnSync(process.execPath, [core, 'pr', command, ...flags], { stdio: 'inherit' });
  if (result.error) console.error(result.error.message);
  process.exitCode = result.status ?? 1;
}
