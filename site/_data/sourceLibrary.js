"use strict";
const { createHash } = require("node:crypto");
const { existsSync, readFileSync } = require("node:fs");
const { dirname, join, resolve } = require("node:path");
const { parseHTML } = require("../lib/dom.cjs");
const registeredSources = require("../library-content/sources.json");

const preview = process.env.AZHOU_LIBRARY_PREVIEW === "1";
const previewInput = process.env.AZHOU_LIBRARY_PREVIEW_INPUT;
if (previewInput && !preview) {
  throw new Error("A private source-library input requires preview mode");
}
const editionPath = previewInput ? resolve(previewInput) : join(__dirname, "../library-content/first-edition.json");
const release = previewInput || existsSync(editionPath)
  ? JSON.parse(readFileSync(editionPath, "utf8"))
  : { sources: registeredSources, articles: [] };
const approved = release.state === "approved";
const stamp = approved ? release.approved_at : preview ? release.preview_at : null;
if ((approved || previewInput) && !Number.isFinite(Date.parse(stamp))) {
  throw new Error("The source-library edition needs a valid publication or preview timestamp");
}

function readEditionBody(file, hash, id) {
  if (typeof file !== "string" || !/^[a-z0-9-]+\.html$/.test(file)) {
    throw new Error(`Invalid source-library body filename: ${id}`);
  }
  const bytes = readFileSync(join(dirname(editionPath), file));
  if (createHash("sha256").update(bytes).digest("hex") !== hash) {
    throw new Error(`Source-library body hash mismatch: ${id}`);
  }
  return bytes.toString("utf8");
}

function chineseTranslation(entry) {
  const record = entry.translation_zh;
  if (!record) return null;
  if (entry.scope !== "full" || /^zh(?:-|$)/i.test(entry.lang) ||
      !entry.sections?.length || record.source_sha256 !== entry.body_sha256 ||
      record.body_file === entry.body_file || typeof record.credit !== "string" || !record.credit.trim()) {
    throw new Error(`Invalid Chinese translation approval: ${entry.id}`);
  }
  const body = readEditionBody(record.body_file, record.body_sha256, entry.id);
  const { document } = parseHTML(`<article>${body}</article>`);
  const sections = [...document.querySelectorAll("h2")].map(heading => ({
    id: heading.id, title: heading.textContent.trim(),
  }));
  if (sections.length !== entry.sections.length ||
      sections.some((section, index) => section.id !== entry.sections[index].id || !section.title)) {
    throw new Error(`Chinese translation chapters must match the original: ${entry.id}`);
  }
  return { body, sections, credit: record.credit.trim() };
}

function essayParagraphs(entry, locale) {
  const paragraphs = entry.essay?.[locale];
  if (paragraphs === undefined) return [];
  if (!Array.isArray(paragraphs) || paragraphs.some(text => typeof text !== "string" || !text.trim())) {
    throw new Error(`Invalid source-library essay: ${entry.id}`);
  }
  return paragraphs;
}

function youtubeVideoId(url) {
  const youtube = ["www.youtube.com", "youtube.com"].includes(url.hostname);
  if (youtube && url.pathname === "/watch" && url.searchParams.getAll("v").length === 1) {
    return url.searchParams.get("v");
  }
  if (url.hostname === "youtu.be") return url.pathname.match(/^\/([\w-]{11})\/?$/)?.[1];
  if (youtube || url.hostname === "www.youtube-nocookie.com") {
    return url.pathname.match(/^\/embed\/([\w-]{11})\/?$/)?.[1];
  }
}

function articleVideos(entry) {
  if (entry.videos === undefined) return [];
  if (!Array.isArray(entry.videos)) throw new Error(`Invalid source-library videos: ${entry.id}`);
  return entry.videos.map((record, index) => {
    const invalid = () => new Error(`Invalid source-library video: ${entry.id}/${index + 1}`);
    if (!record || typeof record.title !== "string" || !record.title.trim() ||
        typeof record.url !== "string" ||
        (record.after !== undefined && (typeof record.after !== "string" || !/^[\w.:-]+$/.test(record.after))) ||
        (record.embed !== undefined && record.embed !== "youtube")) {
      throw invalid();
    }
    const url = URL.parse(record.url);
    if (url?.protocol !== "https:" || url.username || url.password || url.port) throw invalid();
    let officialUrl = url.href;
    let playerUrl;
    if (record.embed === "youtube") {
      const videoId = youtubeVideoId(url);
      if (!videoId || !/^[\w-]{11}$/.test(videoId)) throw invalid();
      officialUrl = `https://www.youtube.com/watch?v=${videoId}`;
      playerUrl = `https://www.youtube-nocookie.com/embed/${videoId}`;
    }
    return { id: `source-video-${entry.id}-${index + 1}`, title: record.title.trim(),
      url: officialUrl, after: record.after, playerUrl };
  });
}

function afterReadingAnchors(html, videos) {
  if (!html || !videos.some(video => video.after)) return { leadVideos: videos, bodyParts: [{ html }] };
  const { document } = parseHTML(`<article>${html}</article>`);
  const parts = [];
  const placed = new Set();
  let text = "";
  const serializer = document.createElement("article");
  for (const node of document.querySelector("article").childNodes) {
    serializer.replaceChildren(node.cloneNode(true));
    text += serializer.innerHTML;
    const attached = node.id ? videos.filter(video => video.after === node.id && !placed.has(video)) : [];
    if (attached.length) {
      parts.push({ html: text, videos: attached });
      attached.forEach(video => placed.add(video));
      text = "";
    }
  }
  parts.push({ html: text });
  return { leadVideos: videos.filter(video => !placed.has(video)), bodyParts: parts };
}

const sources = Object.entries(release.sources).map(([id, record]) => ({ id, ...record }));
const entries = stamp ? release.articles.map((entry) => {
  if (!/^[a-f0-9]{24}$/.test(entry.id) || !["full", "link"].includes(entry.scope) ||
      !entry.sources.every((id) => Object.hasOwn(release.sources, id))) {
    throw new Error(`Invalid source-library entry: ${entry.id}`);
  }
  if (entry.scope === "link" && (entry.body || entry.body_file || entry.body_sha256)) {
    throw new Error(`Link-only source-library entry has a body: ${entry.id}`);
  }
  let readingBody = "";
  if (entry.scope === "full") {
    if (entry.license !== "CC0 1.0") {
      throw new Error(`Unexpected full-text content contract: ${entry.id}`);
    }
    readingBody = readEditionBody(entry.body_file, entry.body_sha256, entry.id);
  }
  return {
    ...entry, readingBody, first_published: stamp,
    note: entry.note || "",
    noteEn: entry.note_en || entry.note || "",
    sourceName: entry.sources.map((id) => release.sources[id].name).join(" / "),
  };
}) : [];
entries.sort((a, b) => (b.published || "").localeCompare(a.published || "") ||
  a.title.localeCompare(b.title));

function localized(page, path) {
  const alternate = { en: path, zh: "/zh" + path };
  return ["en", "zh"].map((lang) => ({ ...page, locale: lang, path: alternate[lang], alternate }));
}

function articleViews(entry) {
  const path = `/library/articles/${entry.id}/`;
  const original = { en: path, zh: "/zh" + path };
  const translation = chineseTranslation(entry);
  const videos = articleVideos(entry);
  const originalBody = afterReadingAnchors(entry.readingBody, videos);
  const translatedBody = translation && afterReadingAnchors(translation.body, videos);
  const hasVideoPlayer = videos.some(video => video.playerUrl);
  if (translation) original.zh += "original/";
  const chinese = { en: path + "translation/", zh: "/zh" + path };
  return ["en", "zh"].flatMap(locale => {
    const shared = { ...entry, locale, essay: essayParagraphs(entry, locale), hasVideoPlayer };
    const originalView = {
      ...shared, ...originalBody, path: original[locale], alternate: original,
      readingLanguage: entry.lang, readingViews: translation ? { original: original[locale], chinese: chinese[locale] } : null,
    };
    if (!translation) return [originalView];
    return [originalView, {
      ...shared, ...translatedBody, path: chinese[locale], alternate: chinese,
      readingViews: originalView.readingViews, readingLanguage: "zh-CN", translationCredit: translation.credit,
      readingBody: translation.body, sections: translation.sections,
    }];
  });
}

const channels = sources.map((source) => ({
  ...source, entries: entries.filter((item) => item.sources.includes(source.id)),
}));
module.exports = {
  preview,
  entries,
  featured: entries.find((entry) => entry.scope === "full"),
  channels,
  sourcePages: channels.flatMap((source) => localized(source, `/library/sources/${source.id}/`)),
  articlePages: entries.flatMap(articleViews),
  searchRows: entries.map(({ id, title, published, kind, sources, note, noteEn }) =>
    ({ id, title, published, kind, sources, note, noteEn })),
};
