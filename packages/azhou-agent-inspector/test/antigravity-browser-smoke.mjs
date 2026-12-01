import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import { once } from 'node:events';
import { mkdtemp, readFile, rm } from 'node:fs/promises';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { promisify } from 'node:util';

const panel = await readFile(new URL('../plugins/antigravity/panel.html', import.meta.url), 'utf8');
const page = `<!doctype html><meta charset="utf-8"><output id="result" data-result="pending"></output>
<script>
  const frame = document.createElement('iframe');
  const theme = new URLSearchParams(location.search).get('theme') || 'light';
  frame.addEventListener('load', () => { frame.contentDocument.documentElement.style.colorScheme = theme; });
  frame.width = '320'; frame.height = '480'; frame.src = '/panel'; document.body.append(frame);
  const send = value => frame.contentWindow.postMessage({jsonrpc:'2.0', ...value}, '*');
  const token = 'a'.repeat(43);
  let refreshId;
  window.addEventListener('message', event => {
    if (event.source !== frame.contentWindow) return;
    const {method, id} = event.data || {};
    if (method === 'ui/initialize') send({id, result:{protocolVersion:'2026-01-26', hostCapabilities:{}}});
    if (method === 'ui/notifications/initialized') send({method:'ui/notifications/tool-result', params:{structuredContent:{state:'running'}, _meta:{'azhou/refresh_token':token}}});
    if (method === 'tools/call') {
      if (event.data.params?.name !== 'refresh_session' || event.data.params?.arguments?.token !== token) throw Error('refresh binding');
      refreshId = id; send({id, result:{structuredContent:{state:'complete', durationMs:1500}}});
    }
  });
  async function wait(condition, label) {
    for (let i=0; i<100; i++) { if (condition()) return; await new Promise(resolve => setTimeout(resolve, 25)); }
    throw Error(label);
  }
  async function run() {
    const element = selector => frame.contentDocument?.querySelector(selector);
    await wait(() => element('#state')?.textContent === '本轮进行中。', 'running state');
    if (element('#timing').hidden !== true) throw Error('running leaked a timing');
    element('#refresh').click();
    await wait(() => element('#duration')?.textContent === '1.5 秒', 'completed timing');
    if (element('#timing').hidden) throw Error('completed timing hidden');
    send({method:'ui/notifications/tool-result', params:{structuredContent:{state:'unbound'}}});
    await wait(() => element('#timing').hidden, 'unbound retained timing');
    if (!element('#refresh').disabled) throw Error('unbound refresh enabled');
    send({id:refreshId, result:{structuredContent:{state:'complete', durationMs:999000}}});
    await new Promise(resolve => setTimeout(resolve, 100));
    if (!element('#timing').hidden) throw Error('stale reply restored timing');
    const body = element('body').getBoundingClientRect();
    if (body.right > 320 || body.left < 0) throw Error('narrow panel overflow');
    if (frame.contentWindow.getComputedStyle(frame.contentDocument.documentElement).colorScheme !== theme) throw Error('theme not applied');
    send({method:'ui/notifications/tool-result', params:{structuredContent:{state:'complete', durationMs:1500}, _meta:{'azhou/refresh_token':token}}});
    await wait(() => element('#duration')?.textContent === '1.5 秒', 'final fixture timing');
  }
  run().then(() => document.querySelector('#result').dataset.result='pass')
    .catch(error => {const result=document.querySelector('#result'); result.dataset.result='fail'; result.textContent=error.message;});
</script>`;
const server = createServer((request, response) => {
  response.writeHead(200, {'content-type': 'text/html; charset=utf-8'});
  response.end(request.url === '/panel' ? panel : page);
});
const profile = await mkdtemp(join(tmpdir(), 'azhou-antigravity-panel-'));
try {
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  const { port } = server.address();
  for (const mode of ['light', 'dark']) {
    const flags = ['--headless', '--no-first-run', '--disable-background-networking',
      `--user-data-dir=${join(profile, mode)}`, '--virtual-time-budget=12000', '--dump-dom',
      `http://127.0.0.1:${port}/?theme=${mode}`];
    if (mode === 'dark') flags.unshift('--force-dark-mode');
    const {stdout} = await promisify(execFile)(process.env.CHROME_BIN || 'google-chrome', flags,
      {timeout: 30_000, maxBuffer: 4_000_000});
    const result = stdout.match(/<output id="result"[^>]*>[\s\S]*?<\/output>/)?.[0];
    assert.match(result ?? '', /data-result="pass"/, `${mode}: ${result ?? 'no DOM result'}`);
    console.log(`PASS: Antigravity panel ${mode}`);
    if (process.env.AZHOU_SCREENSHOT_DIR) {
      const screenshot = [
        '--headless', '--no-first-run', '--disable-background-networking',
        `--user-data-dir=${join(profile, `${mode}-screenshot`)}`, '--virtual-time-budget=12000',
        '--window-size=360,720', `--screenshot=${join(process.env.AZHOU_SCREENSHOT_DIR, `${mode}.png`)}`,
        `http://127.0.0.1:${port}/?theme=${mode}`,
      ];
      if (mode === 'dark') screenshot.unshift('--force-dark-mode');
      await promisify(execFile)(process.env.CHROME_BIN || 'google-chrome', screenshot, {timeout: 30_000});
    }
  }
} finally {
  server.close();
  await rm(profile, {recursive: true, force: true});
}
