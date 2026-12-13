import assert from "node:assert/strict";
import { cp, mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";
import { parseHTML } from "linkedom";
import { checkBuiltSite } from "../test-support/check-built-site.mjs";
import library from "../_data/sourceLibrary.js";
import site from "../_data/site.js";

const built = fileURLToPath(new URL("../_site/", import.meta.url));
async function damagedBuild(t) {
  const root = await mkdtemp(join(tmpdir(), "azhou-built-site-"));
  t.after(() => rm(root, { recursive: true, force: true }));
  await cp(built, root, { recursive: true });
  return root;
}

test("the public build serves every RSS feed, subscription page, article and required resource", async t => {
  const result = await checkBuiltSite();
  assert.equal(result.feeds, library.channels.length + 1);
  assert.equal(result.pages, 4 + library.sourcePages.length);
  assert.equal(result.articles, library.entries.length);
  t.diagnostic(JSON.stringify(result));
});

test("the build gate rejects a feed that was not emitted instead of accepting a 404 fallback", async t => {
  const root = await damagedBuild(t);
  await rm(join(root, "library/rss.xml"));
  await assert.rejects(checkBuiltSite({ root }), /HTTP 404:.*library\/rss\.xml/);
});

test("the build gate rejects malformed RSS even when HTTP returns 200", async t => {
  const root = await damagedBuild(t);
  const path = join(root, "library/rss.xml");
  const xml = await readFile(path, "utf8");
  await writeFile(path, xml.replace("<title>", "<title>invalid & entity "));
  await assert.rejects(checkBuiltSite({ root }), /invalid RSS.*library\/rss\.xml/);
});

test("the build gate rejects subscription URLs that lose the GitHub Pages project prefix", async t => {
  const root = await damagedBuild(t);
  const path = join(root, "index.html");
  const html = await readFile(path, "utf8");
  const wrong = new URL(site.siteUrl).origin + "/library/rss.xml";
  await writeFile(path, html.replaceAll(site.siteUrl + "/library/rss.xml", wrong));
  await assert.rejects(checkBuiltSite({ root }), /RSS links:/);
});

test("the build gate rejects missing subscription metadata rather than passing an empty loop", async t => {
  const root = await damagedBuild(t);
  const path = join(root, "index.html");
  const { document } = parseHTML(await readFile(path, "utf8"));
  for (const element of document.querySelectorAll('link[rel="alternate"][type="application/rss+xml"], details.rss-subscribe')) {
    element.remove();
  }
  await writeFile(path, document.toString());
  await assert.rejects(checkBuiltSite({ root }), /Missing RSS autodiscovery:/);
});

test("RSS autodiscovery cannot mask a missing visible feed link", async t => {
  const root = await damagedBuild(t);
  const path = join(root, "index.html");
  const { document } = parseHTML(await readFile(path, "utf8"));
  document.querySelector(".rss-panel > a[href]").remove();
  await writeFile(path, document.toString());
  await assert.rejects(checkBuiltSite({ root }), /Expected one RSS feed link per panel:/);
});

test("required styles and copy modules cannot disappear from one page", async t => {
  for (const selector of ['link[rel="stylesheet"]', 'script[src$="/copy-control.js"]']) {
    const root = await damagedBuild(t);
    const path = join(root, "index.html");
    const { document } = parseHTML(await readFile(path, "utf8"));
    document.querySelector(selector).remove();
    await writeFile(path, document.toString());
    await assert.rejects(checkBuiltSite({ root }), /Required RSS (stylesheet|copy module):/);
  }
});

test("each homepage distinguishes the two optional plugins by task, host and availability", async () => {
  for (const [file, workbench, kit, standaloneLabel] of [
    ["index.html", /turn duration and output speed in Codex and ZCode/, /Engineering and code review tools for Claude Code and Codex \(candidate\)/, /Standalone pstack \(including ZCode\)/],
    ["zh/index.html", /在 Codex 和 ZCode 查看单轮耗时和生成速度/, /在 Claude Code 和 Codex 使用工程与代码审查工具（候选版）/, /独立版 pstack（含 ZCode）/],
  ]) {
    const { document } = parseHTML(await readFile(join(built, file), "utf8"));
    const rows = [...document.querySelectorAll(".capability-link")];
    const byName = name => rows.find(row => row.querySelector("strong").textContent === name);
    const workbenchLink = byName("Super Workbench");
    const kitLink = byName("Super Engineering Kit");
    assert.ok(workbenchLink, file + " must use the plugin manager’s Workbench name");
    assert.ok(kitLink, file + " must offer the consolidated engineering entry");
    assert.match(workbenchLink.querySelector("small").textContent, workbench);
    assert.match(kitLink.querySelector("small").textContent, kit);
    assert.doesNotMatch(workbenchLink.querySelector("small").textContent, /candidate|experimental|候选|实验/i);
    assert.doesNotMatch(kitLink.querySelector("small").textContent, /ZCode|Antigravity|\bPi\b/i);
    const standalone = kitLink.parentElement.querySelector("a:not(.capability-link)");
    assert.ok(standalone, "standalone pstack must remain discoverable beside the Kit");
    assert.match(standalone.textContent, standaloneLabel);
    assert.equal(standalone.getAttribute("href"), site.blobBase + "/packages/pstack-agent-harness/README.md");
    assert.equal(workbenchLink.getAttribute("href"), site.blobBase + "/packages/azhou-agent-inspector/README.md");
    assert.equal(kitLink.getAttribute("href"), site.blobBase + "/docs/super-engineering-kit.md");
    assert.equal(byName("pstack"), undefined, "standalone internals should not compete with the combined entry");
  }
});
