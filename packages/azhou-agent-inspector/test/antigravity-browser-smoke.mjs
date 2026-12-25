import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import { once } from 'node:events';
import { mkdtemp, readFile, rm } from 'node:fs/promises';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { promisify } from 'node:util';
import { readMcpPanel } from './mcp-panel-fixture.mjs';

const plugin = new URL('../plugins/antigravity/', import.meta.url);
const manifest = JSON.parse(await readFile(new URL('plugin.json', plugin), 'utf8'));
const panel = readMcpPanel(plugin, 'ui://azhou/antigravity.html');
const page = `<!doctype html><meta charset="utf-8"><output id="result" data-result="pending"></output>
<script>
  const frame = document.createElement('iframe');
  const idle = document.createElement('iframe');
  const bindable = document.createElement('iframe');
  const theme = new URLSearchParams(location.search).get('theme') || 'light';
  frame.addEventListener('load', () => { frame.contentDocument.documentElement.style.colorScheme = theme; });
  bindable.addEventListener('load', () => { bindable.contentDocument.documentElement.style.colorScheme = theme; });
  frame.width = '320'; frame.height = '480'; frame.src = '/panel'; document.body.append(frame);
  idle.src = '/panel'; idle.hidden = true; document.body.append(idle);
  bindable.width = '320'; bindable.height = '480'; bindable.src = '/panel'; document.body.append(bindable);
  const send = value => frame.contentWindow.postMessage({jsonrpc:'2.0', ...value}, '*');
  const sendBindable = value => bindable.contentWindow.postMessage({jsonrpc:'2.0', ...value}, '*');
  let token = 'a'.repeat(43);
  let bindToken = 'c'.repeat(43);
  let unexpectedCalls = 0;
  let refreshId;
  let respond = 'complete';
  let bindRespond = 'complete';
  let bindAttempts = 0;
  const bindMessages = [];
  const versions = new Map();
  const expiredNotice = '刷新凭据已过期，当前指标已保留；请重新执行一次会话查询以恢复刷新。';
  const expiredNoticeEn = 'Refresh credential expired. Metrics kept; run /azhou-workbench again to restore.';
  const expiredEmptyNotice = '刷新凭据已过期；请重新执行一次会话查询以恢复刷新。';
  const expiredEmptyNoticeEn = 'Refresh credential expired; run /azhou-workbench again to restore.';
  window.addEventListener('message', event => {
    const {method, id, params} = event.data || {};
    const fromKnown = event.source === frame.contentWindow ||
      event.source === idle.contentWindow ||
      event.source === bindable.contentWindow;
    if (method && fromKnown &&
        method !== 'ui/initialize' && method !== 'ui/notifications/initialized' &&
        !(event.source === frame.contentWindow && method === 'tools/call') &&
        !(event.source === bindable.contentWindow && (method === 'ui/message' || method === 'tools/call'))) {
      unexpectedCalls++;
    }
    if (method === 'ui/initialize' && fromKnown) {
      versions.set(event.source, params?.appInfo?.version);
    }
    if (event.source === idle.contentWindow && method === 'ui/initialize') {
      idle.contentWindow.postMessage({jsonrpc:'2.0', method:'ui/notifications/host-context-changed', params:{locale:'en-US'}}, '*');
      idle.contentWindow.postMessage({jsonrpc:'2.0', id, result:{protocolVersion:'2026-01-26', hostCapabilities:{}, hostContext:{locale:'zh-CN'}}}, '*');
    }
    if (event.source === bindable.contentWindow) {
      if (method === 'ui/initialize') {
        sendBindable({id, result:{protocolVersion:'2026-01-26', hostCapabilities:{message:{}}, hostContext:{locale:'zh-CN'}}});
      }
      if (method === 'ui/message') {
        bindAttempts++;
        bindMessages.push(params);
        if (bindAttempts === 1) sendBindable({id, result:{isError:true}});
        else sendBindable({id, result:{}});
      }
      if (method === 'tools/call') {
        if (params?.name !== 'refresh_session' || params?.arguments?.token !== bindToken) {
          throw Error('bindable refresh binding');
        }
        sendBindable(bindRespond === 'expired' ? {id, result:{isError:true, structuredContent:{state:'expired'}}}
          : {id, result:{structuredContent:{state:'complete', durationMs:1500}}});
      }
    }
    if (event.source !== frame.contentWindow) return;
    if (method === 'ui/initialize') send({id, result:{protocolVersion:'2026-01-26', hostCapabilities:{}, hostContext:{locale:'zh-CN'}}});
    if (method === 'ui/notifications/initialized') send({method:'ui/notifications/tool-result', params:{structuredContent:{state:'running'}, _meta:{'azhou/refresh_token':token}}});
    if (method === 'tools/call') {
      if (event.data.params?.name !== 'refresh_session' || event.data.params?.arguments?.token !== token) throw Error('refresh binding');
      refreshId = id;
      if (respond === 'complete' || respond === 'recovered') {
        send({id, result:{structuredContent:{state:'complete', durationMs:respond === 'complete' ? 1500 : 2000,
          inputTokens:1024, cacheReadTokens:300, outputTokens:120, outputTokensPerSecond:42.5}}});
      } else if (respond === 'failed') {
        send({id, result:{isError:true, structuredContent:{state:'read-error'}}});
      } else if (respond === 'expired') {
        send({id, result:{isError:true, structuredContent:{state:'expired'}}});
      }
    }
  });
  async function wait(condition, label, attempts = 100) {
    for (let i=0; i<attempts; i++) { if (condition()) return; await new Promise(resolve => setTimeout(resolve, 25)); }
    throw Error(label);
  }
  const settle = () => new Promise(resolve => setTimeout(resolve, 50));
  const setHostLocale = (panel, locale) => panel.contentWindow.postMessage(
    {jsonrpc:'2.0', method:'ui/notifications/host-context-changed', params:{locale}}, '*');
  async function inEnglish(panel, check) {
    setHostLocale(panel, 'en-US');
    await wait(() => panel.contentDocument.documentElement.lang === 'en-US', 'host English locale');
    try { return check(); } finally {
      setHostLocale(panel, 'zh-CN');
      await wait(() => panel.contentDocument.documentElement.lang === 'zh-CN', 'host Chinese locale');
    }
  }
  function layout(doc) {
    const box = selector => doc.querySelector(selector).getBoundingClientRect();
    return {header: box('header').height, state: box('#state').top, feedback: box('#feedback').height, summary: box('.summary').top};
  }
  function keptInPlace(bound, expired) {
    return bound.header === expired.header && bound.state === expired.state &&
      expired.summary - bound.summary === expired.feedback - bound.feedback;
  }
  function at256(measure) {
    bindable.width = '256';
    try { return measure(); } finally { bindable.width = '320'; }
  }
  async function run() {
    const element = selector => frame.contentDocument?.querySelector(selector);
    const bindElement = selector => bindable.contentDocument?.querySelector(selector);
    const metric = key => element('[data-metric=' + key + ']');
    const details = () => element('#performance').parentElement;
    const instruction = '在当前对话输入 /azhou-workbench 或请求「打开 Super Workbench」后即可刷新。';
    await wait(() => idle.contentDocument?.querySelector('#state')?.textContent ===
      'Type /azhou-workbench in this conversation or ask to open Super Workbench to refresh.' &&
      idle.contentDocument.documentElement.lang === 'en-US' &&
      !idle.contentDocument.querySelector('#refresh').hidden, 'newer English locale survived stale initialization');
    idle.contentWindow.postMessage({jsonrpc:'2.0', method:'ui/notifications/host-context-changed', params:{theme:'dark'}}, '*');
    await settle();
    if (idle.contentDocument.documentElement.lang !== 'en-US') throw Error('partial host change reset locale');
    setHostLocale(idle, 'zh-CN');
    await wait(() => idle.contentDocument?.querySelector('#state')?.textContent === instruction &&
      !idle.contentDocument.querySelector('#refresh').hidden, 'manual sidebar initial instructions');
    if (!idle.contentDocument.querySelector('#bind-session').hidden) {
      throw Error('bind button shown without message capability');
    }
    const idleRefresh = idle.contentDocument.querySelector('#refresh');
    idleRefresh.click();
    if (!idleRefresh.disabled || unexpectedCalls) throw Error('unbound manual sidebar sent a request');
    await wait(() => bindElement('#bind-session') && !bindElement('#bind-session').hidden &&
      !bindElement('#bind-session').disabled, 'bindable sidebar missing bind button');
    if (bindMessages.length !== 0) throw Error('ui/message sent automatically before user click');
    if (bindElement('#bind-session').textContent !== '绑定当前会话' ||
        bindElement('#bind-session').getAttribute('aria-label') !== '绑定当前会话') {
      throw Error('the unbound bind action lost its name');
    }
    await inEnglish(bindable, () => {
      const action = bindElement('#bind-session');
      if (action.textContent !== 'Bind current session' || action.getAttribute('aria-label') !== 'Bind current session') {
        throw Error('the English bind action and its accessible name do not match');
      }
    });
    const bindBody = bindElement('body').getBoundingClientRect();
    if (bindBody.right > 320 || bindBody.left < 0) throw Error('bindable narrow panel overflow');
    bindElement('#bind-session').click();
    await wait(() => bindElement('#feedback')?.textContent === '发送绑定请求失败，请在对话中输入 /azhou-workbench。' &&
      !bindElement('#bind-session').disabled && !bindElement('#bind-session').hidden, 'bind failure did not recover');
    if (!bindElement('#refresh').disabled) throw Error('bind failure enabled refresh');
    bindElement('#bind-session').click();
    await wait(() => bindAttempts === 2 &&
      bindElement('#feedback')?.textContent === '已发送绑定请求，请稍候。', 'bind message ack');
    const sent = bindMessages[1];
    if (sent?.role !== 'user' || !Array.isArray(sent?.content) ||
        sent.content[0]?.type !== 'text' || !sent.content[0]?.text?.includes('/azhou-workbench')) {
      throw Error('invalid ui/message payload');
    }
    sendBindable({method:'ui/notifications/tool-result', params:{structuredContent:{state:'running'}, _meta:{'azhou/refresh_token':bindToken}}});
    await wait(() => bindElement('#bind-session').hidden && !bindElement('#refresh').disabled, 'bound sidebar state');
    bindRespond = 'expired';
    bindElement('#refresh').click();
    await wait(() => bindElement('#feedback')?.textContent === expiredEmptyNotice, 'expiry before any turn completed claimed kept metrics');
    if (!bindElement('#snapshot').hidden || bindElement('#bind-session').hidden ||
        bindElement('#bind-session').textContent !== '绑定当前会话') {
      throw Error('expiry before any turn completed kept a snapshot or offered rebinding');
    }
    await inEnglish(bindable, () => {
      if (bindElement('#feedback').textContent !== expiredEmptyNoticeEn) {
        throw Error('the empty expiry notice did not follow the panel language');
      }
    });
    if (bindElement('#feedback').textContent !== expiredEmptyNotice) throw Error('the empty expiry notice did not return to Chinese');
    bindRespond = 'complete';
    bindElement('#bind-session').click();
    await wait(() => bindAttempts === 3 && bindElement('#feedback')?.textContent === '已发送绑定请求，请稍候。', 'binding again after expiry without metrics');
    const outside = document.createElement('input');
    document.body.append(outside);
    bindElement('#bind-session').focus();
    if (bindable.contentDocument.activeElement !== bindElement('#bind-session')) throw Error('Rebind could not keep the focus');
    outside.focus();
    if (document.activeElement !== outside || bindable.contentDocument.hasFocus()) throw Error('the focus did not leave the panel');
    bindToken = 'd'.repeat(43);
    sendBindable({method:'ui/notifications/tool-result', params:{structuredContent:{state:'running'}, _meta:{'azhou/refresh_token':bindToken}}});
    await wait(() => bindElement('#bind-session').hidden && !bindElement('#refresh').disabled, 'bound again after expiry without metrics');
    if (document.activeElement !== outside || bindable.contentDocument.hasFocus()) {
      throw Error('a new binding pulled the focus back into the panel while the user was typing elsewhere');
    }
    outside.remove();
    if (!bindElement('#snapshot').hidden || bindElement('#feedback').textContent) throw Error('the new binding kept the empty expiry notice');
    bindElement('#refresh').click();
    await wait(() => bindElement('[data-metric=durationMs]')?.textContent === '1.5 秒', 'bindable refresh completed timing');
    const bindBoundZh = layout(bindable.contentDocument);
    const narrowBoundZh = at256(() => layout(bindable.contentDocument));
    const bindBoundEn = await inEnglish(bindable, () => layout(bindable.contentDocument));
    bindRespond = 'expired';
    bindElement('#refresh').focus();
    if (bindable.contentDocument.activeElement !== bindElement('#refresh') || !bindable.contentDocument.hasFocus()) {
      throw Error('Refresh could not take the focus');
    }
    bindElement('#refresh').click();
    await wait(() => bindElement('#feedback')?.textContent === expiredNotice, 'expired refresh did not explain how to recover');
    if (bindable.contentDocument.activeElement !== bindElement('#bind-session') || !bindable.contentDocument.hasFocus()) {
      throw Error('expiry hid the focused Refresh button without moving the focus to Rebind');
    }
    if (bindElement('#snapshot').hidden || bindElement('[data-metric=durationMs]').textContent !== '1.5 秒') {
      throw Error('expired refresh cleared the bindable timing');
    }
    const bindExpiredZh = layout(bindable.contentDocument);
    const narrowExpiredZh = at256(() => layout(bindable.contentDocument));
    if (!keptInPlace(bindBoundZh, bindExpiredZh)) {
      throw Error('expiry moved the retained metrics: ' + JSON.stringify({bindBoundZh, bindExpiredZh}));
    }
    if (!keptInPlace(narrowBoundZh, narrowExpiredZh)) {
      throw Error('expiry at 256px moved the retained metrics: ' + JSON.stringify({narrowBoundZh, narrowExpiredZh}));
    }
    const bindAction = bindElement('#bind-session');
    if (bindAction.hidden || bindAction.disabled || bindAction.textContent !== '重新绑定' ||
        bindAction.getAttribute('aria-label') !== '重新绑定当前会话' ||
        !bindElement('#refresh').hidden || !bindElement('#refresh').disabled) {
      throw Error('expired refresh did not replace Refresh with rebinding');
    }
    const bindExpiredEn = await inEnglish(bindable, () => {
      const action = bindElement('#bind-session');
      if (action.textContent !== 'Rebind' || action.getAttribute('aria-label') !== 'Rebind current session' ||
          bindElement('#feedback').textContent !== expiredNoticeEn) {
        throw Error('the rebind action or the expired notice did not follow the panel language');
      }
      return layout(bindable.contentDocument);
    });
    if (!keptInPlace(bindBoundEn, bindExpiredEn)) {
      throw Error('expiry moved the retained metrics in English: ' + JSON.stringify({bindBoundEn, bindExpiredEn}));
    }
    bindAction.click();
    if (bindAction.disabled !== true || bindAction.getAttribute('aria-disabled') !== 'true' ||
        bindElement('#feedback').textContent !== '正在请求绑定当前会话…') {
      throw Error('rebinding gave no immediate waiting feedback');
    }
    bindAction.click();
    await wait(() => bindAttempts === 4 && bindElement('#feedback')?.textContent === '已发送绑定请求，请稍候。', 'rebinding after expiry');
    await settle();
    if (bindAttempts !== 4) throw Error('clicking again while waiting sent a second binding request');
    bindAction.focus();
    if (bindable.contentDocument.activeElement !== bindAction || !bindable.contentDocument.hasFocus()) {
      throw Error('Rebind could not take the focus');
    }
    bindRespond = 'complete';
    bindToken = 'e'.repeat(43);
    sendBindable({method:'ui/notifications/tool-result', params:{structuredContent:{state:'running'}, _meta:{'azhou/refresh_token':bindToken}}});
    await wait(() => bindElement('#bind-session').hidden && !bindElement('#refresh').disabled, 'bound again after expiry');
    if (bindable.contentDocument.activeElement !== bindElement('#refresh') || !bindable.contentDocument.hasFocus()) {
      throw Error('a new binding hid the focused Rebind button without moving the focus to Refresh');
    }
    if (!bindElement('#snapshot').hidden || bindElement('#feedback').textContent) throw Error('the new session kept the expired timing');
    bindElement('#refresh').click();
    await wait(() => bindElement('[data-metric=durationMs]')?.textContent === '1.5 秒' &&
      bindElement('#feedback')?.textContent === '已刷新。', 'refresh did not recover after rebinding');
    await wait(() => element('#state')?.textContent === '本轮进行中，完成后可刷新。', 'running state');
    if (versions.size !== 3 || [...versions.values()].some(version => version !== ${JSON.stringify(manifest.version)})) {
      throw Error('Antigravity handshake versions did not match the native manifest');
    }
    if (element('#snapshot').hidden !== true) throw Error('running leaked a timing');
    respond = 'expired';
    element('#refresh').click();
    await wait(() => element('#feedback').textContent === expiredEmptyNotice, 'expiry before any turn completed claimed kept metrics');
    if (!element('#snapshot').hidden) throw Error('expiry before any turn completed showed a snapshot');
    token = 'e'.repeat(43);
    send({method:'ui/notifications/tool-result', params:{structuredContent:{state:'running'}, _meta:{'azhou/refresh_token':token}}});
    await wait(() => !element('#refresh').disabled, 'bound again after expiry without metrics');
    if (element('#feedback').textContent || !element('#snapshot').hidden) throw Error('the new binding kept the empty expiry notice');
    respond = 'complete';
    element('#refresh').click();
    await wait(() => metric('durationMs')?.textContent === '1.5 秒', 'completed timing');
    if (element('#snapshot').hidden) throw Error('completed timing hidden');
    const modelRate = metric('outputTokensPerSecond');
    if (details().hidden || modelRate.textContent !== '42.5 tok/s' ||
        modelRate.previousElementSibling.textContent !== '模型调用均速（含等待）' ||
        !metric('generationTps').parentElement.hidden) throw Error('wrong model invocation reading');
    for (const id of ['#duration-label', '#throughput-label']) {
      if (!element(id).textContent.includes('首次模型调用至空闲')) throw Error('wrong timing window');
    }
    respond = 'failed';
    element('#refresh').click();
    await wait(() => element('#feedback').textContent.includes('刷新失败'), 'refresh failure');
    if (element('#snapshot').hidden || metric('durationMs').textContent !== '1.5 秒') throw Error('failed refresh cleared timing');
    respond = 'recovered';
    element('#refresh').click();
    await wait(() => metric('durationMs').textContent === '2.0 秒' &&
      element('#feedback').textContent === '已刷新。', 'refresh did not recover after the read error');
    respond = 'hold';
    const previousId = refreshId;
    element('#refresh').click();
    await wait(() => refreshId !== previousId, 'second refresh did not start');
    send({method:'ui/notifications/tool-result', params:{structuredContent:{state:'unbound'}}});
    await wait(() => element('#snapshot').hidden, 'unbound retained timing');
    if (!details().hidden) throw Error('unbound retained usage');
    if (!element('#refresh').disabled) throw Error('unbound refresh enabled');
    send({id:refreshId, result:{structuredContent:{state:'complete', durationMs:999000}}});
    await new Promise(resolve => setTimeout(resolve, 100));
    if (!element('#snapshot').hidden) throw Error('stale reply restored timing');
    const body = element('body').getBoundingClientRect();
    if (body.right > 320 || body.left < 0) throw Error('narrow panel overflow');
    if (frame.contentWindow.getComputedStyle(frame.contentDocument.documentElement).colorScheme !== theme) throw Error('theme not applied');
    send({method:'ui/notifications/tool-result', params:{structuredContent:{state:'complete', durationMs:1500}, _meta:{'azhou/refresh_token':token}}});
    await wait(() => metric('durationMs')?.textContent === '1.5 秒', 'final fixture timing');
    if (!details().hidden || metric('effectiveTps').textContent !== '—') throw Error('missing usage shown as measured');
    if (!element('#cache-hit').hidden) throw Error('missing cache rate shown as measured');
    for (const [cacheHitPercent, expected] of [[0, '0%'], [0.001, '<0.1%'], [97.3, '97.3%']]) {
      send({method:'ui/notifications/tool-result', params:{structuredContent:{state:'complete', durationMs:1500,
        cacheHitPercent}, _meta:{'azhou/refresh_token':token}}});
      await wait(() => !element('#cache-hit').hidden && metric('cacheHitPercent')?.textContent === expected,
        'shared cache-rate display: ' + expected);
    }
    send({method:'ui/notifications/tool-result', params:{structuredContent:{state:'complete', durationMs:1500,
      inputTokens:1024, cacheReadTokens:300, outputTokens:120, outputTokensPerSecond:42.5}, _meta:{'azhou/refresh_token':token}}});
    await wait(() => !details().hidden, 'final fixture usage');
    const inputLabel = () => metric('inputTokens').previousElementSibling.textContent;
    if (inputLabel() !== '未缓存输入 Token') throw Error('uncached input not labeled in Chinese');
    await inEnglish(frame, () => {
      if (element('#duration-label').textContent !== 'Duration (first model call to idle, including tools)' ||
          element('#throughput-label').textContent !== 'Output throughput (first model call to idle)') {
        throw Error('Antigravity host-specific meaning was lost in English');
      }
      if (inputLabel() !== 'Uncached input tokens') throw Error('uncached input not labeled in English');
    });
    if (inputLabel() !== '未缓存输入 Token' ||
        element('#duration-label').textContent !== '耗时（首次模型调用至空闲，含工具）' ||
        element('#throughput-label').textContent !== '输出吞吐（首次模型调用至空闲）') {
      throw Error('host-specific Chinese copy did not restore after locale switch');
    }
    const manualBoundZh = layout(frame.contentDocument);
    const manualBoundEn = await inEnglish(frame, () => layout(frame.contentDocument));
    respond = 'expired';
    element('#refresh').click();
    await wait(() => element('#feedback').textContent === expiredNotice, 'expired refresh did not explain how to recover');
    if (element('#snapshot').hidden || metric('durationMs')?.textContent !== '1.5 秒' || details().hidden ||
        metric('outputTokensPerSecond').textContent !== '42.5 tok/s') {
      throw Error('expired refresh cleared the retained timing or usage');
    }
    if (!element('#refresh').disabled || element('#refresh').hidden || !element('#bind-session').hidden) {
      throw Error('expired refresh kept Refresh active or offered messaging without the host capability');
    }
    const manualExpiredZh = layout(frame.contentDocument);
    if (!keptInPlace(manualBoundZh, manualExpiredZh)) {
      throw Error('expiry moved the retained metrics in the manual sidebar: ' +
        JSON.stringify({manualBoundZh, manualExpiredZh}));
    }
    await inEnglish(frame, () => {
      if (element('#feedback').textContent !== expiredNoticeEn || element('#snapshot').hidden) {
        throw Error('the expired notice did not follow the panel language');
      }
      const manualExpiredEn = layout(frame.contentDocument);
      if (!keptInPlace(manualBoundEn, manualExpiredEn)) {
        throw Error('expiry moved the retained metrics in the manual sidebar in English: ' +
          JSON.stringify({manualBoundEn, manualExpiredEn}));
      }
    });
    if (element('#feedback').textContent !== expiredNotice || metric('durationMs')?.textContent !== '1.5 秒') {
      throw Error('the expired notice or timing did not return to Chinese');
    }
    send({method:'ui/notifications/tool-input', params:{arguments:{}}});
    await wait(() => element('#snapshot').hidden, 'a new session query did not clear the retained timing');
    if (element('#feedback').textContent || !element('#refresh').disabled || !details().hidden) {
      throw Error('a new session query kept the expired notice, usage or binding');
    }
    send({method:'ui/notifications/tool-result', params:{structuredContent:{state:'complete', durationMs:999000}}});
    await new Promise(resolve => setTimeout(resolve, 50));
    if (!element('#refresh').disabled || !element('#snapshot').hidden) throw Error('unbound result exposed data');
    token = 'b'.repeat(43);
    send({method:'ui/notifications/tool-result', params:{isError:true, structuredContent:{state:'read-error'},
      _meta:{'azhou/refresh_token':token}}});
    await wait(() => element('#state').dataset.state === 'read-error' &&
      !element('#refresh').disabled, 'trusted initial read error did not allow retry');
    respond = 'complete';
    element('#refresh').click();
    await wait(() => metric('durationMs')?.textContent === '1.5 秒' && element('#feedback').textContent === '已刷新。',
      'trusted refresh after expiry');
    if (unexpectedCalls || !idle.contentDocument.querySelector('#snapshot').hidden) {
      throw Error('binding leaked into the manual sidebar');
    }
  }
  run().then(() => document.querySelector('#result').dataset.result='pass')
    .catch(error => {const result=document.querySelector('#result'); result.dataset.result='fail'; result.textContent=error.message;});
</script>`;
const standalone = panel.replace('</body>', `<output id="result" data-result="pending"></output>
<script>
  const openedInHost = document.querySelector('#state').textContent.includes('/azhou-workbench');
  const expectedLanguage = /^zh(?:[-_]|$)/i.test(navigator.language) ? 'zh-CN' : 'en-US';
  const privatePanel = document.documentElement.lang === expectedLanguage && document.querySelector('#snapshot').hidden &&
    document.querySelector('#refresh').hidden &&
    document.querySelector('#bind-session').hidden;
  document.querySelector('#result').dataset.result = openedInHost && privatePanel ? 'pass' : 'fail';
</script></body>`);
const server = createServer((request, response) => {
  response.writeHead(200, {'content-type': 'text/html; charset=utf-8'});
  response.end(request.url === '/panel' ? panel : request.url === '/standalone' ? standalone : page);
});
const profile = await mkdtemp(join(tmpdir(), 'azhou-antigravity-panel-'));
try {
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  const { port } = server.address();
  for (const mode of ['light', 'dark', 'standalone']) {
    const route = mode === 'standalone' ? '/standalone' : `/?theme=${mode}`;
    const flags = ['--headless', '--no-first-run', '--disable-background-networking',
      `--user-data-dir=${join(profile, mode)}`, '--virtual-time-budget=12000', '--dump-dom',
      `http://127.0.0.1:${port}${route}`];
    if (mode === 'dark') flags.unshift('--force-dark-mode');
    const {stdout} = await promisify(execFile)(process.env.CHROME_BIN || 'google-chrome', flags,
      {timeout: 30_000, maxBuffer: 4_000_000});
    const result = stdout.match(/<output id="result"[^>]*>[\s\S]*?<\/output>/)?.[0];
    assert.match(result ?? '', /data-result="pass"/, `${mode}: ${result ?? 'no DOM result'}`);
    console.log(`PASS: Antigravity panel ${mode}`);
    if (mode !== 'standalone' && process.env.AZHOU_SCREENSHOT_DIR) {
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
