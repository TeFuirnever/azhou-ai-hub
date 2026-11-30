import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { createRequire } from "node:module";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";

const require = createRequire(import.meta.url);
const loader = require.resolve("../_data/sourceLibrary.js");
const sha = body => createHash("sha256").update(body).digest("hex");

function approvedReading(t) {
  const path = mkdtempSync(join(tmpdir(), "azhou-reading-"));
  t.after(() => rmSync(path, { force: true, recursive: true }));
  const original = '<h2 id="opening">Opening</h2><p>Source text.</p>';
  const translation = '<h2 id="opening">开篇</h2><p>正文。</p>';
  writeFileSync(join(path, "source.html"), original);
  writeFileSync(join(path, "translation.html"), translation);
  const entry = {
    id: "a".repeat(24), scope: "full", sources: ["press"], title: "Example", lang: "en", license: "CC0 1.0",
    body_file: "source.html", body_sha256: sha(original), sections: [{ id: "opening", title: "Opening" }],
    translation_zh: { credit: "译者", source_sha256: sha(original), body_file: "translation.html", body_sha256: sha(translation) },
    essay: { zh: ["已审核的随笔。"] },
  };
  const edition = join(path, "edition.json");
  const read = () => {
    writeFileSync(edition, JSON.stringify({
      state: "approved", approved_at: "2026-11-26T09:10:38Z", sources: { press: { name: "Press" } }, articles: [entry],
    }));
    const priorInput = process.env.AZHOU_LIBRARY_PREVIEW_INPUT;
    const priorPreview = process.env.AZHOU_LIBRARY_PREVIEW;
    process.env.AZHOU_LIBRARY_PREVIEW_INPUT = edition;
    process.env.AZHOU_LIBRARY_PREVIEW = "1";
    delete require.cache[loader];
    try {
      return require(loader);
    } finally {
      delete require.cache[loader];
      if (priorInput === undefined) delete process.env.AZHOU_LIBRARY_PREVIEW_INPUT;
      else process.env.AZHOU_LIBRARY_PREVIEW_INPUT = priorInput;
      if (priorPreview === undefined) delete process.env.AZHOU_LIBRARY_PREVIEW;
      else process.env.AZHOU_LIBRARY_PREVIEW = priorPreview;
    }
  };
  return { entry, read, translation };
}

test("a translation gets a locale-appropriate default, same-chapter alternate paths, and available essays", t => {
  const { entry, read, translation } = approvedReading(t);
  const { articlePages, entries } = read();
  const root = `/library/articles/${entry.id}/`;
  const page = path => articlePages.find(view => view.path === path);
  assert.equal(entries.length, 1);
  assert.equal(articlePages.length, 4);
  assert.equal(page(root).readingLanguage, "en");
  assert.equal(page("/zh" + root).readingBody, translation);
  assert.deepEqual(page("/zh" + root).sections, [{ id: "opening", title: "开篇" }]);
  assert.deepEqual(page("/zh" + root).essay, ["已审核的随笔。"]);
  assert.deepEqual(page(root).essay, []);
  assert.equal(page("/zh" + root).readingViews.original, "/zh" + root + "original/");
  assert.equal(page("/zh" + root).alternate.en, root + "translation/");
  assert.equal(page(root + "translation/").alternate.zh, "/zh" + root);
  delete entry.translation_zh;
  assert.equal(read().articlePages.length, 2);
  assert.equal(read().articlePages.some(view => view.readingViews), false);
});

test("translation rejects stale source bindings, invalid bytes, and mismatched chapters", t => {
  const { entry, read } = approvedReading(t);
  const translation = entry.translation_zh;
  entry.translation_zh = { ...translation, source_sha256: "a".repeat(64) };
  assert.throws(read, /Invalid Chinese translation approval/);
  entry.translation_zh = { ...translation, body_sha256: "b".repeat(64) };
  assert.throws(read, /body hash mismatch/);
  entry.translation_zh = translation;
  entry.sections = [{ id: "elsewhere", title: "Elsewhere" }];
  assert.throws(read, /chapters must match/);
});
