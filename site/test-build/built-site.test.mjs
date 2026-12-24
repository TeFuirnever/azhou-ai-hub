import assert from "node:assert/strict";
import { cp, mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";
import { parseHTML } from "../lib/dom.cjs";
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
  const { document, serialize } = parseHTML(await readFile(path, "utf8"));
  for (const element of document.querySelectorAll('link[rel="alternate"][type="application/rss+xml"], details.rss-subscribe')) {
    element.remove();
  }
  await writeFile(path, serialize());
  await assert.rejects(checkBuiltSite({ root }), /Missing RSS autodiscovery:/);
});

test("RSS autodiscovery cannot mask a missing visible feed link", async t => {
  const root = await damagedBuild(t);
  const path = join(root, "index.html");
  const { document, serialize } = parseHTML(await readFile(path, "utf8"));
  document.querySelector(".rss-panel > a[href]").remove();
  await writeFile(path, serialize());
  await assert.rejects(checkBuiltSite({ root }), /Expected one RSS feed link per panel:/);
});

test("required styles and copy modules cannot disappear from one page", async t => {
  for (const selector of ['link[rel="stylesheet"]', 'script[src$="/copy-control.js"]']) {
    const root = await damagedBuild(t);
    const path = join(root, "index.html");
    const { document, serialize } = parseHTML(await readFile(path, "utf8"));
    document.querySelector(selector).remove();
    await writeFile(path, serialize());
    await assert.rejects(checkBuiltSite({ root }), /Required RSS (stylesheet|copy module):/);
  }
});

test("each homepage distinguishes the two optional plugins by task, host and availability", async () => {
  for (const [file, workbench, kit, standaloneLabel] of [
    ["index.html", "See turn metrics in ChatGPT Desktop, ZCode, or a trusted Pi project", "Engineering and review tools for Codex; 63 Skills for Pi (candidate)", "Standalone pstack (including ZCode)"],
    ["zh/index.html", "在 ChatGPT Desktop、ZCode 或已信任的 Pi 项目查看单轮指标", "Codex 工程与代码审查工具；Pi 提供 63 个 Skills（候选版）", "独立版 pstack（含 ZCode）"],
  ]) {
    const { document } = parseHTML(await readFile(join(built, file), "utf8"));
    const rows = [...document.querySelectorAll(".capability-link")];
    const byName = name => rows.filter(row => row.querySelector("strong").textContent === name);
    const workbenchLinks = byName("Super Workbench");
    const kitLinks = byName("Super Engineering Kit");
    assert.equal(workbenchLinks.length, 1, file + " must use the plugin manager’s Workbench name once");
    assert.equal(kitLinks.length, 1, file + " must offer one consolidated engineering entry");
    const [workbenchLink] = workbenchLinks;
    const [kitLink] = kitLinks;
    assert.equal(workbenchLink.querySelector("small").textContent, workbench);
    assert.equal(kitLink.querySelector("small").textContent, kit);
    const alternates = kitLink.parentElement.querySelectorAll("a.capability-alternate");
    assert.equal(alternates.length, 1, "standalone pstack must remain a single secondary entry");
    assert.equal(alternates[0].textContent, standaloneLabel);
    assert.equal(alternates[0].getAttribute("href"), site.blobBase + "/packages/pstack-agent-harness/README.md");
    assert.equal(workbenchLink.getAttribute("href"), site.blobBase + "/packages/azhou-agent-inspector/README.md");
    assert.equal(kitLink.getAttribute("href"), site.blobBase + "/docs/super-engineering-kit.md");
    assert.equal(byName("pstack").length, 0, "standalone internals should not compete with the combined entry");
  }
});

test("support pages distinguish experimental and limited host coverage", async () => {
  for (const file of ["support/index.html", "zh/support/index.html"]) {
    const { document } = parseHTML(await readFile(join(built, file), "utf8"));
    const copy = document.querySelector("#host-coverage").textContent;
    assert.match(copy, /ChatGPT Desktop.*ZCode.*Antigravity Desktop.*Pi/);
    assert.doesNotMatch(copy, /Claude/i);
    assert.match(copy, /experimental|实验性/);
    assert.match(copy, /limited|有限/);
  }
});

test("common skill recovery entry points offer the same localized, non-mutating first step", async () => {
  for (const lang of ["en", "zh"]) {
    const base = lang === "zh" ? "zh/" : "";
    const page = async (path) => parseHTML(await readFile(join(built, base, path), "utf8")).document;
    const support = await page("support/index.html");
    const start = site.pathPrefix + site.routes[lang].support.slice(1);
    const missing = "#skill-not-found";
    const change = "#update-or-uninstall-skill";
    const first = support.querySelector(missing);
    const update = support.querySelector(change);
    assert.ok(first, lang + " support must expose a local discovery step");
    assert.ok(update, lang + " support must expose an ownership check");
    assert.match(first.parentElement.querySelector("p").textContent, lang === "zh" ? /同一项目/ : /same project/);
    assert.match(update.parentElement.querySelector("p").textContent, lang === "zh" ? /先不要改动/ : /make no changes/);
    for (const [section, fragment] of [[first, "check-that-your-host-finds-the-skill"], [update, "upgrade-or-uninstall"]]) {
      const detail = section.parentElement.querySelector("a");
      assert.equal(detail.getAttribute("href"), site.blobBase + "/docs/installation.md#" + fragment);
      assert.equal(detail.getAttribute("hreflang"), "en");
    }
    for (const path of ["index.html", "docs/index.html"]) {
      const document = await page(path);
      assert.ok(document.querySelector(`main a[href="${start + change}"]`), path);
    }
    for (const path of ["index.html", "docs/index.html", "skills/index.html"]) {
      const document = await page(path);
      assert.ok(document.querySelector(`main a[href="${start + missing}"]`), path);
    }
  }
});
