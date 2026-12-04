"use strict";

const { RenderPlugin } = require("@11ty/eleventy");
const { execFileSync } = require("node:child_process");
const { createHash } = require("node:crypto");
const { mkdir, readdir, readFile, rm, writeFile } = require("node:fs/promises");
const { dirname, join, resolve } = require("node:path");
const { parseHTML } = require("linkedom");
const downloads = require("./_data/downloads");
const { pathPrefix, siteUrl } = require("./_data/site");
const library = require("./_data/sourceLibrary");

module.exports = function (eleventyConfig) {
  eleventyConfig.addPlugin(RenderPlugin);
  eleventyConfig.addPassthroughCopy({
    "../assets/site/og-workspace.jpg": "./assets/og-workspace.jpg",
    "../assets/site/workspace-1672.jpg": "./assets/workspace-1672.jpg",
    "../assets/site/workspace-1672.webp": "./assets/workspace-1672.webp",
    "../assets/site/workspace-836.webp": "./assets/workspace-836.webp",
    "../assets/site/azhou-avatar.png": "./assets/azhou-avatar.png",
    "../assets/site/apple-touch-icon.png": "./assets/apple-touch-icon.png",
    "../assets/cursors/azhou-double-hug/Azhou-Double-Hug-3.6.1.cape": "./assets/Azhou-Double-Hug-3.6.1.cape",
    "../assets/cursors/azhou-double-hug/Azhou-Double-Hug-3.6.2.cape": "./assets/Azhou-Double-Hug-3.6.2.cape",
    "./assets": "./assets",
  });
  eleventyConfig.addNunjucksGlobal("archives", downloads().archives);
  eleventyConfig.addNunjucksFilter("scriptJson", (data) => JSON.stringify(data).replaceAll("<", "\\u003c"));
  eleventyConfig.addNunjucksFilter("skillGuideLinks", (html, source) => {
    const { document } = parseHTML(`<main>${html}</main>`);
    const content = document.querySelector("main");
    for (const element of content.querySelectorAll("a[href], img[src]")) {
      const attribute = element.localName === "a" ? "href" : "src";
      const value = element.getAttribute(attribute);
      if (!value || value.startsWith("#")) continue;
      let url;
      try { url = new URL(value, source); } catch {}
      if (url && ["http:", "https:", "mailto:"].includes(url.protocol)) element.setAttribute(attribute, url.href);
      else element.removeAttribute(attribute);
    }
    return content.innerHTML;
  });
  eleventyConfig.on("eleventy.after", async ({ dir }) => {
    const { packages, manifest } = downloads();
    const directory = resolve(dir.output, "downloads");
    const repository = join(__dirname, "..");
    await mkdir(directory, { recursive: true });
    const digests = [];
    for (const { name, sources } of packages) {
      const archive = `${name}.tgz`;
      try {
        execFileSync("git", ["archive", "--format=tar.gz", `--output=${join(directory, archive)}`, "HEAD", ...sources], { cwd: repository });
      } catch (error) {
        throw new Error(`Cannot package ${name} for download: ${String(error.stderr || error.message).trim()}`, { cause: error });
      }
      digests.push(`${createHash("sha256").update(await readFile(join(directory, archive))).digest("hex")}  ${archive}`);
    }
    const expected = new Set(packages.map(({ name }) => `${name}.tgz`));
    for (const file of await readdir(directory)) {
      if (!expected.has(file)) await rm(join(directory, file), { recursive: true, force: true });
    }
    await writeFile(join(dir.output, manifest.slice(1)), `${digests.join("\n")}\n`);
    const { renderFeed } = await import("./lib/rss.mjs");
    const { libraryAgentFiles } = await import("./lib/library-agent.mjs");
    const feeds = [
      { path: "/library/", name: "阿舟来源库", entries: library.entries },
      ...library.channels.map((source) => ({
        path: `/library/sources/${source.id}/`, name: `${source.name} / 阿舟来源库`, entries: source.entries,
      })),
    ];
    for (const feed of feeds) {
      const file = join(dir.output, feed.path, "rss.xml");
      await mkdir(dirname(file), { recursive: true });
      await writeFile(file, renderFeed({
        title: feed.name, link: siteUrl + feed.path, self: siteUrl + feed.path + "rss.xml",
        description: "阿舟来源库新增条目及自写导读",
        entries: feed.entries, sourceTitle: (item) => item.sourceName,
        articleUrl: (item) => `${siteUrl}/library/articles/${item.id}/`,
      }));
    }
    for (const [path, contents] of Object.entries(libraryAgentFiles(library, siteUrl))) {
      const file = join(dir.output, path);
      await mkdir(dirname(file), { recursive: true });
      await writeFile(file, contents);
    }
    if (library.entries.length) {
      execFileSync(join(__dirname, "node_modules", ".bin", "pagefind"),
        ["--site", dir.output, "--glob", "**/library/articles/**/*.html", "--force-language", "zh"],
        { stdio: "inherit" });
    }
  });

  return {
    pathPrefix,
    templateFormats: ["njk"],
    dir: {
      input: "./",
      output: process.env.AZHOU_LIBRARY_PREVIEW === "1" ? ".cache/site-preview" : "_site",
      includes: "_includes",
      data: "_data",
    },
  };
};
