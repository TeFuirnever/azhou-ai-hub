import assert from "node:assert/strict";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { DOMParser } from "../lib/dom.cjs";
import downloads from "../lib/downloads.js";
import site from "../_data/site.js";
import library from "../_data/sourceLibrary.js";
import { startBuiltSite } from "../test-support/built-site.mjs";
import { launchChrome, until } from "./chrome.mjs";

const RELAUNCH_LIMIT = 2;
const server = await startBuiltSite();
let browser, relaunches = 0;
let passed = 0;
const feed = `${site.siteUrl}/library/rss.xml`;
const statusSelector = '#rss-all [role="status"]';
const isOpen = async (page, selector = "#rss-all") => Object.hasOwn(await page.attributes(selector), "open");

async function check(name, options, path, body) {
  for (let attempt = 1; ; attempt++) {
    browser ??= await launchChrome();
    let page;
    try {
      page = await browser.page(server.origin, options);
      await page.navigate(server.url(path));
      await body(page);
      assert.deepEqual(page.exceptions, [], `${name}: page JavaScript exceptions`);
      assert.deepEqual(page.responses.filter(response => response.url.startsWith(server.origin) && response.status >= 400)
        .map(response => [response.status, response.url]), [], `${name}: failed local resources`);
      console.log(`PASS: ${name}`);
      passed++;
      return;
    } catch (error) {
      const failure = error.browserLost ? error : await browser.lost(error, 2000);
      if (!failure.browserLost || relaunches >= RELAUNCH_LIMIT) throw failure;
      relaunches++;
      console.log(`RETRY: ${name} on a new Chrome (attempt ${attempt + 1}; ${failure.message.split("\n").slice(0, 2).join(" ")})`);
    } finally {
      await page?.close();
    }
    await browser.close();
    browser = undefined;
  }
}

async function assertFeedVisible(page, id, expected, width) {
  assert.ok(await isOpen(page, `#${id}`), `${id} disclosure must be open`);
  assert.ok((await page.html(`#${id}-url`)).includes(expected), "The visible address matches the canonical feed");
  assert.equal((await page.attributes(`#${id} .rss-panel a`)).href, expected);
  const panel = await page.box(`#${id} .rss-panel`);
  assert.ok(panel.width > 0 && panel.height > 0, "Subscription content must be visible");
  if (width) {
    const xs = panel.border.filter((_, index) => index % 2 === 0);
    assert.ok(Math.min(...xs) >= -1 && Math.max(...xs) <= width + 1,
      `RSS panel must fit the ${width}px viewport: ${xs}`);
  }
}

async function searchFixture() {
  if (!library.entries.length) return null;
  const catalog = library.entries.map(entry => `${entry.title} ${entry.note} ${entry.noteEn}`).join(" ").toLowerCase();
  let fallback;
  for (const entry of library.entries) {
    const html = await readFile(new URL(`../_site/library/articles/${entry.id}/index.html`, import.meta.url), "utf8");
    const document = new DOMParser().parseFromString(html, "text/html");
    const body = document.querySelector("[data-pagefind-body]");
    assert.ok(body, `Article ${entry.id} must expose a Pagefind body`);
    for (const ignored of body.querySelectorAll("[data-pagefind-ignore], script, style")) ignored.remove();
    const words = body.textContent.match(/[A-Za-z]{7,}|[\p{Script=Han}]{2,8}/gu) ?? [];
    for (const word of words) {
      fallback ??= { id: entry.id, query: word };
      if (!catalog.includes(word.toLowerCase())) return { id: entry.id, query: word };
    }
  }
  assert.ok(fallback, "The populated library needs an indexed word for its browser search check");
  return fallback;
}

try {
  const realChrome = process.env.CHROME_BIN;
  const launchers = await mkdtemp(join(tmpdir(), "azhou-site-launcher-"));
  const launcher = join(launchers, "chrome"), state = join(launchers, "state");
  await writeFile(launcher, `#!/bin/sh\ncount=$(cat "${state}" 2>/dev/null || echo 0)\ncount=$((count + 1))\necho $count > "${state}"\nif [ "$count" = 1 ]; then sleep 30 & echo $! > "${state}.pid"; fi\nexit 1\n`, { mode: 0o755 });
  process.env.CHROME_BIN = launcher;
  const started = Date.now();
  try {
    await assert.rejects(launchChrome(), /Chrome start attempt 3 of 3 failed/, "a launcher that exits before Chrome opens CDP must fail every start attempt");
  } finally {
    if (realChrome === undefined) delete process.env.CHROME_BIN; else process.env.CHROME_BIN = realChrome;
    const descendant = Number(await readFile(`${state}.pid`, "utf8").catch(() => ""));
    if (descendant && Date.now() - started < 30_000) process.kill(descendant, "SIGTERM");
    await rm(launchers, { recursive: true, force: true });
  }
  assert.ok(Date.now() - started < 20_000, `the driver waited ${Date.now() - started} ms for a launcher whose descendant kept its stderr open`);
  console.log("PASS: a launcher whose descendant holds its stderr does not block the next start attempt");
  browser = await launchChrome();
  console.log(`Browser: ${browser.version.product}`);
  let rehearsed = false, lost;
  await check("Chrome lost during a page load is retried", { width: 1200 }, site.routes.en.home, async page => {
    if (rehearsed) return;
    rehearsed = true;
    await page.command("Network.emulateNetworkConditions", { offline: false, latency: 0, downloadThroughput: 1024, uploadThroughput: -1 });
    const url = server.url(site.routes.zh.home);
    const navigation = page.navigate(url).catch(error => error);
    await until(() => page.responses.some(response => response.url === url), "the slowed navigation to commit");
    await delay(500);
    await browser.close();
    lost = await navigation;
    throw lost ?? new Error("the navigation finished although the browser was closed");
  });
  assert.ok(lost?.browserLost, `a browser lost during a page load must be reported as lost: ${lost?.message ?? "the navigation finished"}`);
  assert.match(lost.message, /while waiting for page load/);
  assert.equal(relaunches, 1, "a browser lost during a page load must be retried on a new Chrome");
  relaunches = 0;
  let failedOnALostBrowser = false;
  await check("a failed step on a browser that has gone away is retried", { width: 1200 }, site.routes.en.home, async page => {
    if (failedOnALostBrowser) return;
    failedOnALostBrowser = true;
    await browser.close();
    throw new Error("staged step failure");
  });
  assert.equal(relaunches, 1, "a failed step on a browser that has gone away must be retried on a new Chrome");
  relaunches = 0;
  await check("desktop navigation glides through the gap between links", { width: 1200 }, site.routes.en.home, async page => {
    await page.command("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "no-preference" }] });
    const [first, second] = await page.evaluate(`Array.from(document.querySelectorAll('.site-head nav a')).slice(1, 3).map(a => {
      const { left, right, top, height } = a.getBoundingClientRect();
      return { left, right, y: top + height / 2 };
    })`);
    const move = (x, y) => page.command("Input.dispatchMouseEvent", { type: "mouseMoved", x, y });
    const highlight = () => page.evaluate(`(() => {
      const el = document.querySelector('.nav-indicator');
      const style = getComputedStyle(el);
      return { left: el.getBoundingClientRect().left, opacity: Number(style.opacity), display: style.display };
    })()`);
    await move(first.right - 2, first.y);
    await until(async () => (await highlight()).opacity > .98, "The first link is highlighted");
    assert.ok(second.left > first.right, "There must be a gap between the links");
    await move((first.right + second.left) / 2, first.y);
    const gap = await highlight();
    assert.ok(Math.abs(gap.left - first.left) < 1 && gap.opacity > .98, "The highlight stays visible inside the gap");
    await move(second.left + 2, second.y);
    await until(async () => {
      const { left } = await highlight();
      return left > first.left + 3 && left < second.left - 3;
    }, "The highlight visibly travels toward the next link");
    await until(async () => Math.abs((await highlight()).left - second.left) < 1, "The highlight settles under the next link");
    await page.evaluate(`window.addEventListener("click", event => event.preventDefault(), { capture: true, once: true })`);
    await page.command("Input.dispatchMouseEvent", { type: "mousePressed", x: second.left + 2, y: second.y, button: "left", clickCount: 1 });
    assert.ok(await page.evaluate(`document.querySelector('.nav-indicator').hasAttribute('data-pressed')`),
      "Pointer-down marks the navigation indicator as pressed");
    await page.command("Input.dispatchMouseEvent", { type: "mouseReleased", x: second.left + 2, y: second.y, button: "left", clickCount: 1 });
    assert.ok(await page.evaluate(`!document.querySelector('.nav-indicator').hasAttribute('data-pressed')`),
      "Pointer-up clears the navigation indicator press state");
    await move(second.left + 2, second.y + 80);
    await until(async () => {
      const op = (await highlight()).opacity;
      return op > 0.1 && op < 0.92;
    }, "The highlight fades out after leaving the nav");
    await move(first.right - 2, first.y);
    await until(async () => {
      const { left } = await highlight();
      return left > first.left + 2 && left < second.left - 2;
    }, "Re-entering mid-fade glides back from the current position");
    await until(async () => Math.abs((await highlight()).left - first.left) < 1 && (await highlight()).opacity > .98,
      "The interrupted highlight settles under the re-entered link");
    await page.command("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
    await until(async () => (await highlight()).display === "none", "Reduced motion removes the moving highlight");
  });
  await check("sticky header elevates on scroll and clears at top without horizontal overflow", { width: 1200 }, site.routes.en.home, async page => {
    assert.equal(await page.evaluate(`document.querySelector('.site-head').hasAttribute('data-elevated')`), false);
    await page.evaluate("window.scrollTo(0, 240)");
    await until(() => page.evaluate(`document.querySelector('.site-head').hasAttribute('data-elevated')`),
      "Header elevates when scrolled past the top rule");
    assert.ok(await page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"),
      "Elevated header does not introduce horizontal overflow");
    await page.evaluate("window.scrollTo(0, 0)");
    await until(() => page.evaluate(`!document.querySelector('.site-head').hasAttribute('data-elevated')`),
      "Header clears elevation at the top of the page");
  });
  for (const width of [650, 1440]) {
    await check(`RSS stays under the pointer when rapidly toggled at ${width}px`, { width }, site.routes.en.library, async page => {
      await page.command("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "no-preference" }] });
      const trigger = () => page.evaluate(`(() => {
        const { left, top, width, height } = document.querySelector('#rss-all > summary').getBoundingClientRect();
        return { x: left + width / 2, y: top + height / 2 };
      })()`);
      const original = await trigger();
      const click = async () => {
        await page.command("Input.dispatchMouseEvent", { type: "mousePressed", button: "left", clickCount: 1, ...original });
        await page.command("Input.dispatchMouseEvent", { type: "mouseReleased", button: "left", clickCount: 1, ...original });
      };
      await click();
      await until(() => isOpen(page), "Opening begins");
      const [opened, afterTwoFrames] = await page.evaluate(`(() => {
        const details = document.querySelector('#rss-all');
        const height = () => details.getBoundingClientRect().height;
        const initial = height();
        return new Promise(resolve => {
          requestAnimationFrame(() => requestAnimationFrame(() => resolve([initial, height()])));
        });
      })()`);
      assert.ok(Math.abs(opened - afterTwoFrames) < 1, "The open disclosure has its final height while it fades in");
      await click();
      await until(async () => !await isOpen(page), "Closing starts at the original pointer position");
      const closing = await trigger();
      assert.ok(Math.abs(closing.x - original.x) < 1 && Math.abs(closing.y - original.y) < 1,
        "The trigger remains in place while closing");
      await click();
      await until(() => isOpen(page), "The same pointer position reopens the panel");
      await page.command("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
      await until(() => page.evaluate(`document.querySelector('#rss-all').getAnimations({ subtree: true }).length === 0`),
        "Enabling reduced motion settles the disclosure");
      await assertFeedVisible(page, "rss-all", feed, width);
    });
  }
  const query = await searchFixture();
  for (const lang of ["en", "zh"]) {
    const path = site.routes[lang].library;
    const width = lang === "zh" ? 390 : 1200;
    await check(`${lang}: docs leads to recovery and private reporting at ${width}px`, { width }, site.routes[lang].docs, async page => {
      const support = site.pathPrefix + site.routes[lang].support.slice(1);
      const getHelp = `main a[href="${support}#get-help"]`;
      const discovery = `${site.blobBase}/docs/installation.md#check-that-your-host-finds-the-skill`;
      const localDiscovery = `main a[href="${support}#skill-not-found"]`;
      await page.click(localDiscovery);
      await until(() => page.evaluate(`document.readyState === "complete" &&
        location.pathname === ${JSON.stringify(support)} && location.hash === "#skill-not-found"`),
        "Discovery opens the same-language first step");
      assert.equal((await page.attributes(`main a[href="${discovery}"]`)).hreflang, "en");
      await page.navigate(server.url(site.routes[lang].docs));
      await page.click(getHelp);
      await until(() => page.evaluate(`document.readyState === "complete" &&
        location.pathname === ${JSON.stringify(support)} && location.hash === "#get-help"`),
        "Help opens at the right section");
      const websiteSupport = await page.evaluate(`document.querySelector("#website-support")?.textContent`);
      assert.equal(websiteSupport, lang === "zh"
        ? "官网的正式支持范围仅限桌面版 Google Chrome 和 Safari。"
        : "Official website support is limited to Google Chrome and Safari on desktop.");
      const visibleLinks = await page.evaluate(`[...document.querySelectorAll("main a")]
        .filter(link => link.getClientRects().length).map(link => link.href)`);
      const expectedLinks = [discovery, ...["/discussions", "/issues/new?template=bug.yml", "/security/advisories/new"]
        .map(target => site.githubUrl + target)];
      for (const href of expectedLinks) {
        assert.ok(visibleLinks.includes(href), `The ${href} action is visible`);
      }
      await page.click("#switch-language");
      const other = lang === "en" ? "zh" : "en";
      const translated = site.pathPrefix + site.routes[other].support.slice(1);
      await until(() => page.evaluate(`document.readyState === "complete" &&
        location.pathname === ${JSON.stringify(translated)} && location.hash === "#get-help"`),
        "Changing language keeps the help section");
    });
    const skillsPath = site.routes[lang].skills;

    const installCommand = `npx skills add ${site.siteUrl}${downloads.catalog().archives["super-ask-azhou"]} --agent codex`;
    for (const entry of [`${site.routes[lang].home}#install`, `${skillsPath}#super-ask-azhou`]) {
      await check(`${lang}: copy the Ask Azhou download command from ${entry} at ${width}px`, { width }, entry, async page => {
        const manual = '[data-manual-install="super-ask-azhou"]';
        const source = "#install-super-ask-azhou";
        await page.permission("clipboard-read", "granted");
        await page.permission("clipboard-write", "granted");
        if (!await isOpen(page, manual)) await page.click(`${manual} > summary`);
        await page.click('button[data-copy="install-super-ask-azhou"]');
        assert.equal(await page.evaluate(`document.querySelector("${source}").textContent`), installCommand);
        assert.equal(await page.evaluate("navigator.clipboard.readText()"), installCommand);
        assert.ok(await page.evaluate(`document.querySelector("${source}").parentElement.scrollWidth <=
          document.querySelector("${source}").parentElement.clientWidth + 1`), "The command fits without horizontal scrolling");
      });
    }
    await check(`${lang}: install prompt opens on clipboard denial`, { width }, `${site.routes[lang].home}#install`, async page => {
      const prompt = "#agent-install-super-ask-azhou";
      const fallback = ".home-setup-copy [data-copy-fallback]";
      const copy = 'button[data-copy="agent-install-super-ask-azhou"]';
      await until(() => page.evaluate(`document.querySelector('${copy}').getClientRects().length > 0`), "Install copy button is ready");
      assert.equal(await isOpen(page, fallback), false, "The raw prompt stays closed normally");
      await page.permission("clipboard-write", "denied");
      await page.click(copy);
      await until(() => isOpen(page, fallback), "Denied copy opens the manual prompt");
      assert.ok(await page.evaluate(`document.querySelector('${prompt}').getClientRects().length > 0`));
      assert.equal(await page.evaluate(`document.activeElement.matches('${copy}')`), true, "Recovery keeps focus at the action");
    });
    await check(`${lang}: open Ask Azhou without clearing the skill search`, { width }, `${skillsPath}?q=super-archify`, async page => {
      const row = "#super-ask-azhou";
      assert.ok(Object.hasOwn(await page.attributes(row), "hidden"));
      await page.click("#ask-azhou-install-link");
      await until(() => isOpen(page, `${row} > details`), "Ask Azhou card opens");
      assert.equal(await page.evaluate('new URLSearchParams(location.search).get("q")'), "super-archify");
      assert.equal(await page.evaluate('document.querySelector("#skill-search").value'), "super-archify");
      assert.equal((await page.attributes(row)).hidden, undefined);
      await until(() => page.evaluate(`document.querySelector("${row} summary").getBoundingClientRect().bottom <= innerHeight`),
        "Ask Azhou appears in the viewport");
      await page.evaluate(`document.querySelector("${row} summary").focus()`);
      await page.key("Enter");
      await until(async () => Object.hasOwn(await page.attributes(row), "hidden"), "Closing the card restores the filtered list");
      assert.equal(await page.evaluate('document.activeElement.id'), "ask-azhou-install-link");

      await page.click("#clear-skill-search");
      await page.click("#ask-azhou-install-link");
      await until(() => isOpen(page, `${row} > details`), "Ask Azhou opens after clearing search");
      assert.equal(await page.evaluate('document.querySelector("#skill-search").value'), "");
      await page.click("#switch-language");
      const other = lang === "en" ? "zh" : "en";
      const translated = site.pathPrefix + site.routes[other].skills.slice(1);
      const undo = other === "zh" ? "撤销清除" : "Undo clear";
      await until(() => page.evaluate(`document.readyState === "complete" &&
        location.pathname === ${JSON.stringify(translated)} && location.hash === "${row}" &&
        document.querySelector("#clear-skill-search")?.textContent === ${JSON.stringify(undo)}`),
        "Changing language keeps the open Ask Azhou card and the undo action");
      await page.click("#clear-skill-search");
      assert.equal(await page.evaluate('document.querySelector("#skill-search").value'), "super-archify");

      await page.evaluate(`document.querySelector("${row} summary").focus()`);
      await page.key("Enter");
      await page.click("#switch-language");
      const original = site.pathPrefix + skillsPath.slice(1);
      await until(() => page.evaluate(`document.readyState === "complete" && location.pathname === ${JSON.stringify(original)}`),
        "Returns to the original language");
      assert.equal(await page.evaluate("location.hash"), "");
      assert.equal(await page.evaluate(`document.querySelector("${row} > details").open`), false);
      assert.equal(await page.evaluate('document.querySelector("#skill-search").value'), "super-archify");
    });

    await check(`${lang}: translated skill guide restores applied search, draft and focus at ${width}px`, { width }, skillsPath, async page => {
      const row = "#super-archify";
      const search = "#skill-search";
      const guide = `${row} [data-catalog-link]`;
      await page.click(search);
      await page.command("Input.insertText", { text: "super-archify" });
      assert.equal(await page.evaluate('new URLSearchParams(location.search).has("q")'), false);
      await page.key("Enter");
      await until(() => page.evaluate('new URLSearchParams(location.search).get("q") === "super-archify"'), "The catalog applies the submitted term");
      const otherRow = "#super-rederive";
      assert.equal(await page.evaluate(`document.querySelector("${otherRow}").hidden`), true);
      await page.command("Input.insertText", { text: " draft " });
      assert.equal(await page.evaluate('new URLSearchParams(location.search).get("q")'), "super-archify");
      assert.equal(await page.evaluate(`document.querySelector("${row}").hidden`), false);
      await page.evaluate(`document.querySelector("${row} summary").focus()`);
      await page.key("Enter");
      await until(() => isOpen(page, `${row} > details`), "The relevant result opens");
      await page.evaluate(`document.querySelector("${guide}").focus()`);
      await page.key("Enter");
      const returnReady = 'new URLSearchParams(document.querySelector("#skill-return")?.search).get("q") === "super-archify"';
      await until(() => page.evaluate(returnReady), "The guide restores its return link");
      assert.ok(await page.evaluate(`Boolean(document.querySelector('.skill-guide-text a[href*="references/repository-authoring.md"]'))`));
      assert.ok(await page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"));
      await page.evaluate('document.querySelector("#switch-language").focus()');
      await page.key("Enter");
      const other = lang === "en" ? "zh" : "en";
      const translated = site.pathPrefix + site.routes[other].skills.slice(1);
      await until(() => page.evaluate(`location.pathname === ${JSON.stringify(translated + "super-archify/")} && (${returnReady})`),
        "The translated guide restores its return link");
      await page.evaluate('document.querySelector("#skill-return").focus()');
      await page.key("Enter");
      await until(() => page.evaluate(`location.pathname === ${JSON.stringify(translated)} &&
        document.readyState === "complete" && document.activeElement?.matches("${guide}")`),
        "Return restores focus to the guide link");
      assert.equal(await page.evaluate('new URLSearchParams(location.search).get("q")'), "super-archify");
      assert.equal(await page.evaluate('document.querySelector("#skill-search").value'), "super-archify draft ");
      assert.equal(await page.evaluate(`document.querySelector("${otherRow}").hidden`), true);
      assert.equal(await page.evaluate("location.hash"), row);
      await page.click("#clear-skill-search");
      await page.click("#clear-skill-search");
      assert.equal(await page.evaluate('new URLSearchParams(location.search).get("q")'), "super-archify");
      assert.equal(await page.evaluate('document.querySelector("#skill-search").value'), "super-archify draft ");
    });

    const foundation = "#super-azhou-doctor";
    await check(`${lang}: Foundation install shows the local checkout path`, { width }, `${skillsPath}?q=super-archify${foundation}`, async page => {
      const guide = `${site.blobBase}/docs/installation.md#checkout-assisted-setup`;
      const manual = `${foundation} [data-manual-install]`;
      assert.ok(await isOpen(page, `${foundation} > details`));
      assert.ok((await page.html("#agent-install-super-azhou-doctor")).includes(lang === "zh" ? "本地 Hub 仓库" : "local Hub checkout"));
      if (!await isOpen(page, manual)) await page.click(`${manual} > summary`);
      assert.equal((await page.attributes(`${manual} a`)).href, guide);
      assert.equal(await page.evaluate(`document.querySelector("${manual} code") === null`), true,
        "A checkout-only skill does not show the ordinary install command");
      await page.evaluate(`document.querySelector("${foundation} > details > summary").focus()`);
      await page.key("Enter");
      await until(async () => Object.hasOwn(await page.attributes(foundation), "hidden"), "Closing the deep-linked card restores the filter");
      assert.equal(await page.evaluate('document.activeElement.id'), "clear-skill-search");
    });

    await check(`${lang}: homepage RSS opens at ${width}px`, { width }, site.routes[lang].home, async page => {
      await page.click(".rss-subscribe > summary");
      const id = (await page.attributes(".rss-subscribe")).id;
      await until(() => isOpen(page, `#${id}`), "Homepage RSS opens");
      await assertFeedVisible(page, id, feed, width);
    });
    await check(`${lang}: cursor pendant stays local and respects input preferences`, { width: 1100 }, site.routes[lang].home, async page => {
      const toggle = "[data-cursor-pendant-toggle]";
      const pendant = "[data-cursor-pendant]";
      const grid = ".cursor-demo-grid";
      assert.ok(await page.evaluate('matchMedia("(hover: hover) and (pointer: fine)").matches'),
        "The desktop Chrome fixture must report a fine pointer");
      const hidden = async selector => Object.hasOwn(await page.attributes(selector), "hidden");
      const pressed = async () => (await page.attributes(toggle))["aria-pressed"];
      const setMotion = (value, extra = []) => page.command("Emulation.setEmulatedMedia", {
        features: [{ name: "prefers-reduced-motion", value }, ...extra],
      });
      assert.ok(await hidden(toggle), "Reduced motion uses the static preview");
      assert.equal(await page.evaluate(`document.querySelectorAll("${grid} .cursor-demo-tile").length`), 4);
      const download = 'section[aria-labelledby="cursor-theme"] a[download]';
      assert.ok((await page.attributes(download)).href.endsWith("/Azhou-Double-Hug-3.6.2.cape"));
      await setMotion("no-preference");
      await until(async () => !(await hidden(toggle)), "Fine pointer reveals the pendant toggle");
      assert.equal(await pressed(), "false");
      const centerDemo = () => page.evaluate(`(async () => {
        const demo = document.querySelector("${grid}");
        demo.scrollIntoView({ block: "center", behavior: "instant" });
        await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
        const { left, top, width, height } = demo.getBoundingClientRect();
        const x = left + width / 2;
        const y = top + height / 2;
        return { left, top, right: left + width, bottom: top + height, x, y,
          reachable: demo.contains(document.elementFromPoint(x, y)) };
      })()`);
      const move = async (x, y) => {
        await page.command("Input.dispatchMouseEvent", { type: "mouseMoved", x, y });
        await page.evaluate("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))");
      };
      const clickToggleAndReturnToDemo = async expected => {
        await page.click(toggle);
        assert.equal(await pressed(), expected, "The button accepts an actual mouse click");
        const current = await centerDemo();
        assert.ok(current.reachable, "The demo center is a valid mouse target after scrolling");
        await move(current.x, current.y);
      };
      let point = await centerDemo();
      assert.ok(point.reachable, "The demo center is a valid mouse target");
      await move(point.x, point.y);
      assert.ok(await hidden(pendant), "Moving the pointer cannot enable the pendant");
      await page.evaluate(`document.querySelector("${toggle}").focus({ preventScroll: true })`);
      await page.key("Enter");
      assert.equal(await pressed(), "true");
      assert.ok(await hidden(pendant), "Enabling still waits for movement inside the demo");
      await move(point.x + 8, point.y);
      await until(async () => !(await hidden(pendant)), "The pendant appears with the mouse in the demo");
      await page.evaluate(`(() => {
        const grid = document.querySelector("${grid}");
        grid.style.height = "76px";
        for (const tile of grid.querySelectorAll('.cursor-demo-tile')) {
          tile.style.minHeight = "0";
          tile.style.paddingBlock = "0";
        }
      })()`);
      const targetY = () => page.evaluate(`Number(document.querySelector("${pendant}").style.transform.match(/, ([-.\\d]+)px/)[1])`);
      point = await centerDemo();
      await move(point.x, point.top + 3);
      const firstY = await targetY();
      await move(point.x, point.top + 9);
      const secondY = await targetY();
      assert.ok(secondY > firstY, `The pendant follows vertically in a short single-row demo (${firstY} to ${secondY})`);
      await page.evaluate(`(() => {
        const grid = document.querySelector("${grid}");
        grid.style.removeProperty("height");
        for (const tile of grid.querySelectorAll('.cursor-demo-tile')) {
          tile.style.removeProperty("min-height");
          tile.style.removeProperty("padding-block");
        }
      })()`);
      point = await centerDemo();
      const maxLeft = await page.evaluate(`(() => {
        const grid = document.querySelector("${grid}");
        return grid.getBoundingClientRect().left + grid.clientLeft + grid.clientWidth - 32 - 18;
      })()`);
      const targetX = () => page.evaluate(`Number(document.querySelector("${pendant}").style.transform.match(/translate\\(([-.\\d]+)px/)[1])`);
      const gridLeft = await page.evaluate(`document.querySelector("${grid}").getBoundingClientRect().left + document.querySelector("${grid}").clientLeft`);
      await move(maxLeft - 20, point.y);
      const slidingStart = await targetX();
      await move(maxLeft - 6, point.y);
      const slidingEnd = await targetX();
      assert.ok(slidingEnd >= slidingStart && slidingEnd > maxLeft - gridLeft - 1, "The pendant slides to the safe edge before switching");
      await move(maxLeft - 3, point.y);
      const switched = await targetX();
      assert.ok(switched < slidingEnd - 32, "The pendant switches sides when clearance falls below 4px");
      assert.equal(await page.evaluate(`getComputedStyle(document.querySelector("${pendant}")).transitionDuration`),
        "0.04s", "The pendant keeps its brief motion when switching sides");
      await move(maxLeft - 8, point.y);
      assert.ok(await targetX() < slidingEnd - 32, "The pendant keeps its side within the hysteresis band");
      await move(maxLeft - 13, point.y);
      assert.ok(await targetX() > switched + 32, "The pendant returns after the preferred side has enough room");
      await move(point.right - 3, point.bottom - 3);
      await until(() => page.evaluate(`(() => {
        const grid = document.querySelector("${grid}").getBoundingClientRect();
        const pendant = document.querySelector("${pendant}");
        const pos = pendant.getBoundingClientRect();
        return pos.width > 0 && pos.left >= grid.left && pos.right <= grid.right
          && pos.top >= grid.top && pos.bottom <= grid.bottom
          && getComputedStyle(pendant).pointerEvents === "none";
      })()`), "The decorative pendant remains inside the demo at the lower-right edge");

      const grab = "#cursor-demo-grab";
      const target = await page.evaluate(`(() => {
        const rect = document.querySelector("${grab}").getBoundingClientRect();
        return { x: rect.x + rect.width / 2, y: rect.y + rect.height / 2 };
      })()`);
      const mouse = { ...target, button: "left", clickCount: 1 };
      await move(target.x, target.y);
      await page.command("Input.dispatchMouseEvent", { ...mouse, type: "mousePressed" });
      assert.equal((await page.attributes(grab))["data-grabbing"], "true");
      await page.command("Input.dispatchMouseEvent", { ...mouse, type: "mouseReleased" });
      assert.ok(!Object.hasOwn(await page.attributes(grab), "data-grabbing"));
      const sprite = () => page.evaluate(`document.querySelector("${pendant} img").getAttribute("src")`);
      assert.ok((await sprite()).endsWith("grab@2x.png"), "A click alone does not trigger a hug");
      await page.command("Input.dispatchMouseEvent", { ...mouse, type: "mousePressed" });
      await page.command("Input.dispatchMouseEvent", { type: "mouseMoved", x: target.x + 10, y: target.y, button: "left", buttons: 1 });
      await page.command("Input.dispatchMouseEvent", { ...mouse, x: target.x + 10, type: "mousePressed", button: "right", buttons: 3 });
      await page.command("Input.dispatchMouseEvent", { ...mouse, x: target.x + 10, type: "mouseReleased", buttons: 2 });
      assert.ok((await sprite()).endsWith("grabbing@2x.png"), "Releasing the primary drag triggers a hug while the secondary button is still held");
      await page.command("Input.dispatchMouseEvent", { ...mouse, x: target.x + 10, type: "mouseReleased", button: "right" });
      await move(target.x + 11, target.y);
      assert.ok((await sprite()).endsWith("grabbing@2x.png"), "Moving preserves an active hug");
      await until(async () => (await sprite()).endsWith("grab@2x.png"), "The hug returns to idle");
      await until(() => page.evaluate(`(() => {
        const image = document.querySelector("${pendant} img");
        return image.currentSrc.endsWith("pendant-blink@2x.png") && image.complete && image.naturalWidth === 64;
      })()`), "The settled pendant displays the decoded blink frame", 8000);
      await move(target.x + 12, target.y);
      assert.ok((await sprite()).endsWith("grab@2x.png"), "Moving cancels a blink");
      await page.command("Input.dispatchMouseEvent", { ...mouse, type: "mousePressed" });
      await page.command("Input.dispatchMouseEvent", { type: "mouseMoved", x: target.x + 10, y: target.y, button: "left", buttons: 1 });
      await page.evaluate(`document.querySelector("${grid}").dispatchEvent(new PointerEvent("pointercancel", { pointerType: "mouse", bubbles: true }))`);
      assert.ok(await hidden(pendant), "Pointer cancellation hides the pendant and cancels the drag");
      await page.command("Input.dispatchMouseEvent", { ...mouse, x: target.x + 10, type: "mouseReleased" });
      await move(target.x, target.y);
      assert.ok((await sprite()).endsWith("grab@2x.png"), "A cancelled drag does not trigger a hug");
      await move(point.x, point.bottom + 20);
      await until(() => hidden(pendant), "Leaving the demo hides the pendant");
      assert.equal(await pressed(), "true");
      assert.ok(await page.evaluate(`(() => {
        const demo = document.querySelector("${grid}");
        const { left, top } = demo.getBoundingClientRect();
        const options = { bubbles: true, pointerType: "mouse", button: 0, clientX: left + 50, clientY: top + 50 };
        demo.dispatchEvent(new PointerEvent("pointerenter", options));
        demo.dispatchEvent(new PointerEvent("pointerdown", options));
        const dragged = { ...options, clientX: options.clientX + 8 };
        demo.dispatchEvent(new PointerEvent("pointermove", dragged));
        demo.dispatchEvent(new MouseEvent("mouseup", dragged));
        return document.querySelector("${pendant} img").getAttribute("src").endsWith("grabbing@2x.png");
      })()`), "A primary drag completed before the first rendered frame still triggers a hug");
      await page.evaluate(`document.querySelector("${grid}").dispatchEvent(new PointerEvent("pointerleave"))`);
      const text = await page.evaluate(`(() => {
        const content = document.querySelector('section[aria-labelledby="cursor-theme"] .home-setup-copy p').firstChild;
        const sample = new Range();
        sample.setStart(content, 0);
        sample.setEnd(content, 8);
        const rect = sample.getBoundingClientRect();
        return { left: rect.left, right: rect.right, y: rect.top + rect.height / 2, expected: sample.toString().trim() };
      })()`);
      const start = { x: text.left + 1, y: text.y };
      const end = { x: text.right - 1, y: text.y };
      await page.command("Input.dispatchMouseEvent", { ...start, type: "mousePressed", button: "left", clickCount: 1 });
      await page.command("Input.dispatchMouseEvent", { ...end, type: "mouseMoved", button: "left", buttons: 1 });
      await page.command("Input.dispatchMouseEvent", { ...end, type: "mouseReleased", button: "left", clickCount: 1 });
      assert.equal(await page.evaluate("getSelection().toString().trim()"), text.expected);

      await move(point.x, point.y);
      await until(async () => !(await hidden(pendant)), "Returning to the demo restores the pendant");
      await setMotion("reduce");
      await until(() => hidden(pendant), "Changing the motion preference hides the active pendant");
      assert.ok(await hidden(toggle));
      await setMotion("no-preference");
      await until(async () => !(await hidden(toggle)), "The toggle returns when preferences allow it");
      assert.equal(await pressed(), "false", "Restoring preferences must not reactivate the pendant");
      await clickToggleAndReturnToDemo("true");
      await until(async () => !(await hidden(pendant)), "Click can enable the pendant again");
      await setMotion("no-preference", [{ name: "forced-colors", value: "active" }]);
      await until(() => hidden(pendant), "Forced colors hides the active pendant");
      assert.ok(await hidden(toggle));
      await setMotion("no-preference");
      await until(async () => !(await hidden(toggle)), "Leaving forced colors restores the toggle");
      assert.equal(await pressed(), "false");
      await clickToggleAndReturnToDemo("true");
      await until(async () => !(await hidden(pendant)), "The pendant can be enabled again after forced colors");
      await clickToggleAndReturnToDemo("false");
      assert.ok(await hidden(pendant), "Closing remains effective on later mouse movement");
    });

    await check(`${lang}: RSS mouse and keyboard activation at ${width}px`, { width }, path, async page => {
      assert.equal(await isOpen(page), false);
      for (let count = 0; count < 40; count++) {
        await page.key("Tab");
        if (await page.evaluate('document.activeElement === document.querySelector("#rss-all > summary")')) break;
      }
      assert.equal(await page.evaluate('document.activeElement === document.querySelector("#rss-all > summary")'), true,
        "The subscription summary must be keyboard reachable");
      await page.key("Enter");
      await until(() => isOpen(page), "Enter opens RSS");
      await assertFeedVisible(page, "rss-all", feed, width);
      await page.key(" ");
      await until(async () => !(await isOpen(page)), "Space closes RSS");
      await page.click("#rss-all > summary");
      await until(() => isOpen(page), "Click opens RSS");
      await assertFeedVisible(page, "rss-all", feed, width);
    });

    await check(`${lang}: real clipboard success, denial and retry`, { width }, path, async page => {
      await page.permission("clipboard-read", "granted");
      await page.permission("clipboard-write", "granted");
      await page.evaluate(`navigator.clipboard.writeText(${JSON.stringify(`before-copy-${lang}`)})`);
      await page.click("#rss-all > summary");
      await until(async () => !Object.hasOwn(await page.attributes("#rss-all .copy-actions"), "hidden"), "Clipboard control enabled");
      await page.click('#rss-all [data-copy="rss-all-url"]');
      await until(async () => (await page.attributes(statusSelector))["data-state"] === "success", "Native clipboard write succeeds");
      assert.equal(await page.evaluate("navigator.clipboard.readText()"), feed);
      assert.ok((await page.html(`${statusSelector} [data-copy-message]`)).includes(lang === "zh" ? "已复制" : "Copied"));

      if (lang === "en") {
        await page.command("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "no-preference" }] });
        const sample = await page.evaluate(`new Promise((resolve, reject) => {
          const status = document.querySelector('${statusSelector}');
          const button = document.querySelector('#rss-all [data-copy="rss-all-url"]');
          const clipboard = navigator.clipboard;
          const write = clipboard.writeText.bind(clipboard);
          const deadline = performance.now() + 4500;
          function observe(time) {
            const before = Number(getComputedStyle(status).opacity);
            if (before <= .8 && before >= .15) {
              clipboard.writeText = text => new Promise(resolve => setTimeout(resolve, 100)).then(() => write(text));
              button.click();
              clipboard.writeText = write;
              const after = Number(getComputedStyle(status).opacity);
              setTimeout(() => resolve({ before, after, whilePending: Number(getComputedStyle(status).opacity) }), 60);
            } else if (time > deadline) reject(new Error('Did not observe the confirmation fading out'));
            else requestAnimationFrame(observe);
          }
          requestAnimationFrame(observe);
        })`);
        assert.ok(Math.abs(sample.before - sample.after) < .08, "A second copy starts from the visible opacity");
        assert.ok(sample.whilePending >= sample.before - .08, "The confirmation does not disappear while the next copy is settling");
        await until(() => page.evaluate(`(() => {
          const status = document.querySelector('${statusSelector}');
          return status.dataset.state === 'success' && Number(getComputedStyle(status).opacity) > .95;
        })()`), "The second confirmation returns to full visibility");
      }

      await page.permission("clipboard-read", "denied");
      await page.permission("clipboard-write", "denied");
      await page.click('#rss-all [data-copy="rss-all-url"]');
      await until(async () => (await page.attributes(statusSelector))["data-state"] === "error", "Denied clipboard reports recovery");
      assert.ok((await page.html(`${statusSelector} [data-copy-message]`)).includes(lang === "zh" ? "手动复制" : "Select and copy"));
      await assertFeedVisible(page, "rss-all", feed, width);
      assert.equal(await page.selectText("#rss-all-url"), feed,
        "A native pointer drag can select the complete address after denial");

      await page.permission("clipboard-read", "granted");
      await page.permission("clipboard-write", "granted");
      await page.evaluate(`navigator.clipboard.writeText(${JSON.stringify(`before-retry-${lang}`)})`);
      await page.click('#rss-all [data-copy="rss-all-url"]');
      await until(async () => (await page.attributes(statusSelector))["data-state"] === "success", "Clipboard retry succeeds");
      assert.equal(await page.evaluate("navigator.clipboard.readText()"), feed);
    });

    await check(`${lang}: RSS remains usable with page JavaScript disabled`, { javascript: false, width }, path, async page => {
      assert.equal(await isOpen(page), false);
      await page.click("#rss-all > summary");
      await until(() => isOpen(page), "Native no-JS details opens");
      await assertFeedVisible(page, "rss-all", feed, width);
      assert.ok(Object.hasOwn(await page.attributes("#rss-all .copy-actions"), "hidden"), "No-JS page must keep inactive copy buttons hidden");
    });

    if (library.channels.length) {
      const source = library.channels[0];
      const sourceFeed = `${site.siteUrl}/library/sources/${source.id}/rss.xml`;
      await check(`${lang}: source RSS opens at 390px`, { width: 390 }, `${path}sources/${source.id}/`, async page => {
        await page.click(".rss-subscribe > summary");
        const id = (await page.attributes(".rss-subscribe")).id;
        await until(() => isOpen(page, `#${id}`), "Source RSS opens");
        await assertFeedVisible(page, id, sourceFeed, 390);
      });
    }

    const selectedSource = library.entries[0]?.sources[0];
    if (selectedSource) {
      const sourcePath = `${path}sources/${selectedSource}/`;
      await check(`${lang}: return from an article to its source selections`, { width }, sourcePath, async page => {
        const article = ".library-source-content .edition-item:first-child h3 a";
        await page.evaluate(`document.querySelector("${article}").focus()`);
        await page.key("Enter");
        await until(() => page.evaluate(`document.querySelector("#library-return")?.pathname === ${JSON.stringify(site.pathPrefix + sourcePath.slice(1))}`), "Article return points at the originating source");
        await page.evaluate('document.querySelector("#library-return").focus()');
        await page.key("Enter");
        await until(() => page.evaluate(`location.pathname === ${JSON.stringify(site.pathPrefix + sourcePath.slice(1))}`), "Returns to the originating source");
      });
    }

    const archived = library.entries.find(entry => entry.scope === "full");
    if (archived) {
      const article = `${path}articles/${archived.id}/`;
      await check(`${lang}: language switch preserves a visible subsection link`, { width: 1200 }, article, async page => {
        const fragment = await page.evaluate(`(() => {
          const subsection = document.querySelector(".reading-body :is(h3, h4)[id]");
          if (!subsection) return "";
          location.hash = subsection.id;
          return location.hash;
        })()`);
        if (!fragment) return;
        await until(() => page.evaluate(`document.querySelector(".reading-body :target")?.getBoundingClientRect().top >= 0`),
          "The subsection is visible");
        const other = lang === "en" ? "zh" : "en";
        await page.click("#switch-language");
        await until(() => page.evaluate(`document.documentElement?.lang === ${JSON.stringify(other === "zh" ? "zh-CN" : "en")}
          && location.hash === ${JSON.stringify(fragment)}`), "Language switch keeps the exact subsection");
      });

      await check(`${lang}: article TOC tracks reading position on scroll without changing location.hash`, { width: 1200 }, article, async page => {
        const chapters = await page.evaluate(`Array.from(document.querySelectorAll('.article-toc a')).map(a => {
          const el = document.getElementById(decodeURIComponent(a.hash.slice(1)));
          return el ? { hash: a.hash, top: el.getBoundingClientRect().top } : null;
        }).filter(Boolean)`);
        if (chapters.length < 2) return;
        const target = chapters[1];
        await page.evaluate(`window.scrollTo({ top: Math.max(0, scrollY + ${target.top} - 120), behavior: "instant" })`);
        await until(() => page.evaluate(`document.querySelector('.article-toc a[aria-current="location"]')?.getAttribute('href') === ${JSON.stringify(target.hash)}`),
          "Scrolling into a chapter marks it as the current TOC location");
        assert.equal(await page.evaluate("location.hash"), "", "Scroll tracking must not rewrite location.hash");
      });

      const search = `?q=${encodeURIComponent(archived.title)}#results-title`;
      await check(`${lang}: reloading a translated reading chapter keeps the return context`, { width }, path + search, async page => {
        await until(async () => (await page.attributes("#library-status"))["data-state"] === "done", "Archived text appears in the list");
        await page.evaluate(`document.querySelector('#library-results [data-entry-id="${archived.id}"] h3 a').focus()`);
        await page.key("Enter");
        await until(() => page.evaluate('Boolean(document.querySelector(".article-toc"))'), "Archive opens");
        const other = lang === "en" ? "zh" : "en";
        const translated = site.pathPrefix + site.routes[other].library.slice(1);
        await page.evaluate('document.querySelector("#switch-language").focus()');
        await page.key("Enter");
        await until(() => page.evaluate(`location.pathname.startsWith(${JSON.stringify(translated + "articles/")}) &&
          document.querySelector("#library-return")?.hash === "#results-title"`), "The translated archive remembers the list");
        await page.command("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "no-preference" }] });
        if (!await isOpen(page, ".article-toc")) {
          await page.evaluate('document.querySelector(".article-toc summary").focus()');
          await page.key("Enter");
        }
        const chapter = await page.evaluate(`(() => {
          const link = document.querySelector(".article-toc li:last-child a");
          const heading = document.getElementById(decodeURIComponent(link.hash.slice(1)));
          if (heading.getBoundingClientRect().top < 2 * innerHeight) throw new Error("Choose a distant chapter");
          link.focus({ preventScroll: true });
          window.addEventListener("click", () => {
            window.chapterTopAtClick = heading.getBoundingClientRect().top;
          }, { once: true });
          return link.hash;
        })()`);
        await page.key("Enter");
        await until(() => page.evaluate(`location.hash === ${JSON.stringify(chapter)} && Boolean(history.state?.libraryReturn)`),
          "Following the chapter preserves the return information");
        assert.ok(await page.evaluate("window.chapterTopAtClick >= 0 && window.chapterTopAtClick < innerHeight"),
          "A distant chapter is visible in the click that selects it");
        const loaded = await page.evaluate("performance.timeOrigin");
        await page.command("Page.reload");
        await until(() => page.evaluate(`performance.timeOrigin > ${loaded} &&
          document.querySelector("#library-return")?.hash === "#results-title"`), "Reloaded chapter restores the return information");
        await page.evaluate('document.querySelector("#library-return").focus()');
        await page.key("Enter");
        await until(() => page.evaluate(`location.pathname === ${JSON.stringify(translated)} && location.hash === "#results-title"`),
          "Returns to the translated search list and anchor");
      });
    }

    if (query) {
      await check(`${lang}: built Pagefind index answers a real query`, { width }, `${path}#results-title`, async page => {
        await until(async () => !Object.hasOwn(await page.attributes("#library-search"), "hidden"), "Search script is ready");
        await page.click("#library-query");
        await page.command("Input.insertText", { text: query.query });
        await page.key("Enter");
        await until(async () => (await page.attributes("#library-status"))["data-state"] === "done", "Real indexed search completes");
        assert.equal(await page.evaluate(`Boolean(document.querySelector('#library-results [data-entry-id="${query.id}"] [data-excerpt]'))`), true,
          "The real indexed article and its excerpt must be rendered");
        const loaded = page.responses.filter(response => response.status === 200).map(response => new URL(response.url).pathname);
        assert.ok(loaded.some(path => path === `${site.pathPrefix}pagefind/pagefind.js`), "The real Pagefind entry module must load");
        assert.ok(loaded.some(path => path.startsWith(`${site.pathPrefix}pagefind/wasm.`) && path.endsWith(".pagefind")), `The Pagefind WASM index must load: ${loaded.join(", ")}`);
        assert.ok(loaded.some(path => path.startsWith(`${site.pathPrefix}pagefind/fragment/`)), "Pagefind must retrieve a real article fragment");
        const other = lang === "en" ? "zh" : "en";
        const translated = site.pathPrefix + site.routes[other].library.slice(1);
        const draft = " unfinished draft";
        await page.evaluate('document.querySelector("#library-query").focus()');
        await page.command("Input.insertText", { text: draft });
        assert.equal(await page.evaluate('document.querySelector("#library-query").value'), query.query + draft);
        await page.evaluate(`document.querySelector('#library-results [data-entry-id="${query.id}"] h3 a').focus()`);
        await page.key("Enter");
        await until(() => page.evaluate(`document.querySelector("#library-return")?.search.includes("q=")`), "Article remembers its query");
        await page.evaluate('document.querySelector("#switch-language").focus()');
        await page.key("Enter");
        await until(() => page.evaluate(`document.querySelector("#library-return")?.pathname === ${JSON.stringify(translated)} && document.querySelector("#library-return").search.includes("q=")`),
          "The translated article keeps its return query");
        await page.evaluate('document.querySelector("#library-return").focus()');
        await page.key("Enter");
        await until(() => page.evaluate(`location.pathname === ${JSON.stringify(translated)} && document.querySelector("#library-status")?.dataset.state === "done"`),
          "The translated list restores the search results");
        assert.equal(await page.evaluate('document.querySelector("#library-query").value'), query.query + draft);
        assert.equal(await page.evaluate("location.hash"), "#results-title");
        await until(() => page.evaluate(`document.activeElement.matches('#library-results [data-entry-id="${query.id}"] h3 a')`),
          "Returning to the translated list restores focus to the opened result");
        assert.equal(await page.evaluate(`Boolean(document.querySelector('#library-results [data-entry-id="${query.id}"]'))`), true);
      });
    } else {
      console.log(`SKIP: ${lang} Pagefind query (the published library is empty)`);
    }
  }

  await check("CSS transitions and keyframes animate compositor-only properties", { width: 1200 }, site.routes.en.home, async page => {
    const violations = await page.evaluate(`(() => {
      const allowed = new Set(["transform", "opacity", "clip-path"]);
      const bad = [];
      function walk(rules) {
        for (const rule of rules) {
          if (rule.type === CSSRule.STYLE_RULE) {
            const prop = rule.style.transitionProperty;
            if (prop && prop !== "none") {
              for (const item of prop.split(",").map(s => s.trim()).filter(Boolean)) {
                if (!allowed.has(item)) bad.push({ kind: "transition", selector: rule.selectorText, prop: item });
              }
            }
          } else if (rule.type === CSSRule.KEYFRAMES_RULE) {
            for (const keyframe of rule.cssRules) {
              for (let i = 0; i < keyframe.style.length; i++) {
                const name = keyframe.style[i];
                if (!allowed.has(name)) bad.push({ kind: "keyframe", name: rule.name, prop: name });
              }
            }
          } else if ("cssRules" in rule) {
            walk(rule.cssRules);
          }
        }
      }
      for (const sheet of document.styleSheets) {
        try { walk(sheet.cssRules); } catch {}
      }
      return bad;
    })()`);
    assert.deepEqual(violations, [], `Expected compositor-only CSS animations, found: ${JSON.stringify(violations)}`);
  });

  for (const [label, routePath] of [
    ["home-en", site.routes.en.home],
    ["home-zh", site.routes.zh.home],
    ["skills-en", site.routes.en.skills],
    ["skills-zh", site.routes.zh.skills],
    ["library-en", site.routes.en.library],
    ["library-zh", site.routes.zh.library],
  ]) {
    await check(`zero layout shift (CLS = 0) on ${label}`, { width: 1440 }, routePath, async page => {
      const cls = await page.evaluate(`(async () => {
        let total = 0;
        const sources = [];
        const observer = new PerformanceObserver((list) => {
          for (const entry of list.getEntries()) {
            if (!entry.hadRecentInput) {
              total += entry.value;
              for (const source of entry.sources || []) {
                const n = source.node;
                sources.push(n ? (n.tagName + (n.id ? "#" + n.id : "") + (typeof n.className === "string" && n.className ? "." + n.className.trim().split(/\\s+/).join(".") : "")) : "unknown");
              }
            }
          }
        });
        observer.observe({ type: "layout-shift", buffered: true });
        window.scrollTo(0, 600);
        await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
        window.scrollTo(0, 0);
        await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
        observer.disconnect();
        return { total, sources };
      })()`);
      assert.equal(cls.total, 0, `Expected CLS === 0 on ${routePath}, got ${cls.total} (${cls.sources.join(", ")})`);
    });
  }

  for (const [label, routePath] of [
    ["home-en", site.routes.en.home],
    ["home-zh", site.routes.zh.home],
  ]) {
    await check(`print media resets featured heading color to black on ${label}`, { width: 1200 }, routePath, async page => {
      await page.command("Emulation.setEmulatedMedia", { media: "print" });
      const headingColor = await page.evaluate(`getComputedStyle(document.querySelector(".edition-feature h3")).color`);
      assert.equal(headingColor, "rgb(0, 0, 0)", `Expected print .edition-feature h3 color to be black on ${routePath}, got ${headingColor}`);
    });
  }

  await check("rapid interruption across nav, disclosures, and in-page glide settles cleanly", { width: 1200 }, site.routes.en.home, async page => {
    await page.command("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "no-preference" }] });
    const links = await page.evaluate(`Array.from(document.querySelectorAll('.site-head nav a:not(.brand)')).slice(0, 4).map(a => {
      const r = a.getBoundingClientRect();
      return { x: r.left + r.width / 2, y: r.top + r.height / 2, left: r.left };
    })`);
    for (let i = 0; i < 6; i++) {
      const target = links[i % links.length];
      await page.command("Input.dispatchMouseEvent", { type: "mouseMoved", x: target.x, y: target.y });
    }
    const last = links[5 % links.length];
    await until(async () => await page.evaluate(`(() => {
      const el = document.querySelector('.nav-indicator');
      return Math.abs(el.getBoundingClientRect().left - ${last.left}) < 2 && Number(getComputedStyle(el).opacity) > 0.98;
    })()`), "Rapid nav sweep settles cleanly on the final target");

    await page.evaluate(`(() => {
      const target = document.getElementById("capabilities");
      const top = Math.max(0, window.scrollY + target.getBoundingClientRect().top - innerHeight * 0.5);
      window.scrollTo(0, top);
    })()`);
    await page.click('a[href="#install"]');
    await page.command("Input.dispatchMouseEvent", { type: "mouseWheel", x: 600, y: 400, deltaX: 0, deltaY: -120 });
    await new Promise(resolve => setTimeout(resolve, 260));
    const abortedAtTop = await page.evaluate(`Math.abs(document.getElementById("install").getBoundingClientRect().top - 89) > 20`);
    assert.ok(abortedAtTop, "Wheel input mid-glide must abort in-page smooth scroll without snapping back");
  });

  await check("rapid disclosure toggles settle cleanly on skills catalog", { width: 1200 }, site.routes.en.skills, async page => {
    await page.command("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "no-preference" }] });
    for (let i = 0; i < 6; i++) {
      await page.click("#skill-list > li:first-child > details > summary");
    }
    assert.equal(await page.evaluate(`document.querySelector("#skill-list > li:first-child > details").open`), false);
    await page.click("#skill-list > li:first-child > details > summary");
    assert.equal(await page.evaluate(`document.querySelector("#skill-list > li:first-child > details").open`), true);
  });

  for (const width of [1440, 390]) {
    await check(`no horizontal overflow across core routes at ${width}px (light/dark, reduced-motion)`, { width }, site.routes.en.home, async page => {
      for (const theme of ["light", "dark"]) {
        for (const routePath of [site.routes.en.home, site.routes.zh.home, site.routes.en.skills, site.routes.zh.library]) {
          await page.command("Emulation.setDeviceMetricsOverride", { width, height: 844, deviceScaleFactor: 1, mobile: width === 390 });
          await page.command("Emulation.setEmulatedMedia", {
            features: [{ name: "prefers-color-scheme", value: theme }, { name: "prefers-reduced-motion", value: "reduce" }],
          });
          await page.navigate(server.url(routePath));
          const dims = await page.evaluate(`({ inner: window.innerWidth, scroll: document.documentElement.scrollWidth })`);
          assert.equal(dims.inner, width, `Expected innerWidth ${width} on ${routePath} (${theme}), got ${dims.inner}`);
          assert.ok(dims.scroll <= dims.inner + 1, `Horizontal overflow at ${width}px (${theme}) on ${routePath}: ${dims.scroll} > ${dims.inner}`);
          if (routePath === site.routes.en.home) {
            assert.equal(await page.evaluate(`getComputedStyle(document.querySelector(".nav-indicator")).display`), "none");
            assert.equal(await page.evaluate(`document.querySelector("[data-cursor-pendant-toggle]").hidden`), true);
            if (width === 390) {
              const h1Left = await page.evaluate(`document.querySelector(".home-hero h1").getBoundingClientRect().left`);
              assert.ok(h1Left >= 12, `Expected 390px home hero gutter >= 12px, got ${h1Left}`);
            }
          }
        }
      }
    });
  }
  console.log(`Browser smoke passed: ${passed} scenarios${relaunches ? ` after ${relaunches} Chrome relaunch${relaunches > 1 ? "es" : ""}` : ""}`);
} finally {
  await browser?.close();
  await server.close();
}
