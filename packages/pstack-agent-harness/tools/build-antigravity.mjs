#!/usr/bin/env node
// Materialize a separate experimental plugin from the assembled Codex tree.
import { cpSync, lstatSync, mkdirSync, readFileSync, readdirSync, realpathSync, writeFileSync } from 'node:fs';
import { basename, dirname, isAbsolute, join, parse, relative, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createHash } from 'node:crypto';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const source = join(root, 'harness/pstack/codex');
const destination = process.argv[2];
if (process.argv.length !== 3 || !destination || !isAbsolute(destination)) {
  throw new Error('Provide one absolute path to a new plugin directory.');
}
if (resolve(destination) !== destination) throw new Error('Output path must be normalized.');

function rejectLinks(path) {
  const entry = lstatSync(path);
  if (entry.isSymbolicLink()) throw new Error(`Symbolic link in source: ${path}`);
  if (entry.isDirectory()) for (const name of readdirSync(path)) rejectLinks(join(path, name));
  else if (!entry.isFile()) throw new Error(`Non-regular source: ${path}`);
}

function sourceFingerprint() {
  const hash = createHash('sha256');
  function visit(label, path) {
    const entry = lstatSync(path);
    if (entry.isSymbolicLink()) throw new Error(`Symbolic link in source: ${path}`);
    hash.update(`${label}\0${entry.mode & 0o777}\0`);
    if (entry.isDirectory()) {
      for (const name of readdirSync(path).sort()) visit(`${label}/${name}`, join(path, name));
    } else if (entry.isFile()) {
      const contents = readFileSync(path);
      hash.update(`${contents.length}\0`);
      hash.update(contents);
    } else throw new Error(`Non-regular source: ${path}`);
  }
  for (const name of ['skills', 'docs', 'agents', 'LICENSE', 'plugin.json']) visit(`runtime/${name}`, join(source, name));
  for (const name of ['LICENSE-cursor-team-kit', 'LICENSE-thermos', 'NOTICE-skills.md', 'NOTICE.md', 'hub-runtime/antigravity/adapter.md', 'hub-runtime/antigravity/setup.md', 'hub-runtime/antigravity/session-start.mjs', 'tools/build-antigravity.mjs']) {
    visit(name, join(root, name));
  }
  return hash.digest('hex');
}

const parentPath = dirname(destination);
const parsedRoot = parse(parentPath).root;
let ancestor = parsedRoot;
for (const part of parentPath.slice(parsedRoot.length).split(sep).filter(Boolean)) {
  ancestor = join(ancestor, part);
  if (lstatSync(ancestor).isSymbolicLink()) throw new Error('Output path cannot traverse a symbolic link.');
}
for (const path of [join(root, 'harness'), join(root, 'harness/pstack'), source,
                    join(root, 'hub-adapters'), join(root, 'hub-runtime'),
                    join(root, 'hub-runtime/antigravity'), join(root, 'tools')]) {
  if (lstatSync(path).isSymbolicLink()) throw new Error(`Symbolic link in source path: ${path}`);
}
const parent = realpathSync(parentPath);
const target = join(parent, basename(destination));
const inSource = relative(realpathSync(root), target);
if (!inSource || (!inSource.startsWith(`..${sep}`) && inSource !== '..' && !isAbsolute(inSource))) {
  throw new Error('Output must be outside the pstack package.');
}
for (const name of ['skills', 'docs', 'agents', 'LICENSE']) rejectLinks(join(source, name));
const before = sourceFingerprint();
mkdirSync(target);
for (const name of ['skills', 'docs', 'LICENSE']) {
  cpSync(join(source, name), join(target, name), {
    recursive: true, errorOnExist: true, force: false,
    filter: path => path !== join(source, 'skills', 'setup-pstack'),
  });
}
for (const name of ['LICENSE-cursor-team-kit', 'LICENSE-thermos', 'NOTICE-skills.md', 'NOTICE.md']) {
  cpSync(join(root, name), join(target, name), { errorOnExist: true, force: false });
}
const adapter = readFileSync(join(root, 'hub-runtime/antigravity/adapter.md'), 'utf8');
writeFileSync(join(target, 'docs/harness/antigravity.md'), adapter, { flag: 'wx' });
const prefix = 'Before following this skill in Antigravity, read [the Antigravity adapter](../../docs/harness/antigravity.md). Its host and safety limits take precedence over Cursor and Codex instructions.\n\n';
const codexIntro = /^In Codex, read \[the Codex adapter\]\(\.\.\/\.\.\/docs\/harness\/codex\.md\).*\n\n/m;
for (const name of readdirSync(join(target, 'skills'))) {
  const path = join(target, 'skills', name, 'SKILL.md');
  const text = readFileSync(path, 'utf8');
  const end = text.indexOf('\n---\n', 4);
  if (!text.startsWith('---\n') || end < 0) throw new Error(`Invalid skill entry: ${name}`);
  const content = text.replace(codexIntro, '');
  writeFileSync(path, content.slice(0, end + 5) + '\n' + prefix + content.slice(end + 5));
}
mkdirSync(join(target, 'skills', 'setup-pstack'));
cpSync(join(root, 'hub-runtime/antigravity/setup.md'), join(target, 'skills', 'setup-pstack', 'SKILL.md'), { errorOnExist: true, force: false });
mkdirSync(join(target, 'scripts'));
cpSync(join(root, 'hub-runtime/antigravity/session-start.mjs'), join(target, 'scripts/session-start.mjs'), { errorOnExist: true, force: false });
const hooks = { 'pstack-session-start': { enabled: false, SessionStart: [
  { type: 'command', command: 'node ./scripts/session-start.mjs', timeout: 10 },
] } };
writeFileSync(join(target, 'hooks.json'), JSON.stringify(hooks, null, 2) + '\n', { flag: 'wx' });
mkdirSync(join(target, 'references', 'pstack-agents'), { recursive: true });
cpSync(join(source, 'agents'), join(target, 'references', 'pstack-agents'), { recursive: true });
mkdirSync(join(target, 'agents'));
for (const file of readdirSync(join(source, 'agents'))) {
  if (!file.endsWith('.md')) continue;
  const role = file.slice(0, -3);
  for (const tier of ['inherit', 'flash', 'pro']) {
    const name = tier === 'inherit' ? role : `${role}-${tier}`;
    const content = `---\nname: ${name}\ndescription: Follow the bundled ${role} role instructions for a pstack task using the ${tier} tier.\nmainAgent: false\nsubagent: true\nmodel: ${tier}\n---\n\nRead ../references/pstack-agents/${file} and ../docs/harness/antigravity.md before the task. Host rules and the adapter take precedence.\n`;
    writeFileSync(join(target, 'agents', `${name}.md`), content, { flag: 'wx' });
  }
}
const sourceManifest = JSON.parse(readFileSync(join(source, 'plugin.json'), 'utf8'));
const manifest = { name: 'pstack-azhouzhou', displayName: 'pstack', version: sourceManifest.version,
  description: 'Experimental pstack workflows for Antigravity.', author: sourceManifest.author,
  homepage: sourceManifest.homepage, repository: sourceManifest.repository, license: sourceManifest.license };
writeFileSync(join(target, 'plugin.json'), JSON.stringify(manifest, null, 2) + '\n', { flag: 'wx' });
writeFileSync(join(target, 'README.md'), '# pstack for Antigravity\n\nExperimental build. Read docs/harness/antigravity.md before use. setup-pstack selects a tier for this session only. The optional SessionStart hook is disabled by default; no persistent model-sheet lifecycle is included.\n', { flag: 'wx' });
if (sourceFingerprint() !== before) throw new Error('Source changed during build; inspect the incomplete output before reuse.');
console.log(JSON.stringify({ status: 'prepared', path: target, source_sha256: before }));
