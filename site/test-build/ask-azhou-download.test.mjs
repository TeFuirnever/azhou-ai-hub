import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdir, mkdtemp, readdir, readFile, rm, stat } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";
import { parseHTML } from "linkedom";
import site from "../_data/site.js";
import downloads from "../lib/downloads.js";
import { startBuiltSite } from "../test-support/built-site.mjs";

const root = fileURLToPath(new URL("../../", import.meta.url));
const built = join(root, "site/_site");
const directory = join(built, "downloads");
const { archives, manifest, packages } = downloads.catalog();
const PUBLIC_SITE = "https://tefuirnever.github.io/azhou-ai-hub";
const { SKILLS_CLI } = downloads;
const COMMAND = /^((?:SKILLS_[A-Z_]+=\d+ )*)npx skills add (\S+) --agent codex( -y)?$/;
const PAGES = ["", "zh/", "skills/", "zh/skills/", "agent-rules-books/", "zh/agent-rules-books/"];
const DOCUMENTS = [
  "README.md", "README.zh-CN.md", "docs/installation.md",
  "docs/agent-rules-books.md", "docs/agent-rules-books.zh-CN.md", "skills/super-ask-azhou/SKILL.md",
];
const git = args => execFileSync("git", args, { cwd: root });
const numbers = size => `compressed ${size.compressed}, extracted ${size.extracted}`;

function committed(sources) {
  return git(["ls-tree", "-r", "-z", "HEAD", "--", ...sources]).toString().split("\0").filter(Boolean)
    .map(entry => {
      const [meta, file] = entry.split("\t");
      return { file, id: meta.split(" ")[2] };
    }).sort((a, b) => a.file.localeCompare(b.file));
}

async function unpackedFiles(folder, prefix = "") {
  const files = [];
  for (const entry of await readdir(folder, { withFileTypes: true })) {
    const file = prefix + entry.name;
    if (entry.isDirectory()) files.push(...await unpackedFiles(join(folder, entry.name), `${file}/`));
    else files.push(file);
  }
  return files.sort((a, b) => a.localeCompare(b));
}

function packageName(url) {
  return Object.keys(archives).find(name => [`${site.siteUrl}${archives[name]}`, `${PUBLIC_SITE}${archives[name]}`].includes(url));
}

function shownCommand(name, url = `${site.siteUrl}${archives[name]}`, yes = false) {
  return downloads.commandFor(downloads.overridesFor(name, measured[name]), url, { yes });
}

let measured, measuring;
const publishedSizes = () => measuring ??= (async () => {
  const sizes = {};
  const unpacked = await mkdtemp(join(tmpdir(), "azhou-downloads-"));
  try {
    for (const { name } of packages) {
      const file = join(directory, `${name}.tgz`);
      const target = join(unpacked, name);
      await mkdir(target);
      execFileSync("tar", ["-xzf", file, "-C", target]);
      let extracted = 0;
      for (const path of await unpackedFiles(target)) extracted += (await readFile(join(target, path))).length;
      sizes[name] = { compressed: (await stat(file)).size, extracted };
    }
  } finally {
    await rm(unpacked, { recursive: true, force: true });
  }
  measured = sizes;
  return sizes;
})();

test("the site serves exactly the committed bytes of every Hub Skill and Agent Rules Book package", async t => {
  const server = await startBuiltSite();
  t.after(() => server.close());
  const unpacked = await mkdtemp(join(tmpdir(), "azhou-downloads-"));
  t.after(() => rm(unpacked, { recursive: true, force: true }));
  assert.deepEqual((await readdir(directory)).sort(),
    [...packages.map(({ name }) => `${name}.tgz`), "manifest.sha256"].sort(),
    "downloads/ holds one archive per catalog package and nothing else");
  let total = 0;
  const lines = [];
  for (const { name, sources } of packages) {
    const file = join(directory, `${name}.tgz`);
    const response = await fetch(server.url(archives[name]));
    assert.equal(response.status, 200, archives[name]);
    const served = Buffer.from(await response.arrayBuffer());
    assert.deepEqual(served, await readFile(file), archives[name]);
    total += served.length;
    const target = join(unpacked, name);
    await mkdir(target);
    execFileSync("tar", ["-xzf", file, "-C", target]);
    const expected = committed(sources);
    assert.deepEqual(await unpackedFiles(target), expected.map(({ file: path }) => path), `${name} archive entries`);
    for (const { file: path, id } of expected) {
      const bytes = await readFile(join(target, path));
      assert.equal(createHash("sha1").update(`blob ${bytes.length}\0`).update(bytes).digest("hex"), id, `${name}: ${path}`);
    }
    lines.push(`${createHash("sha256").update(served).digest("hex")}  ${name}.tgz`);
  }
  assert.ok(total <= 60_000_000, `downloads/ must stay within 60 MB, got ${total} bytes`);
  assert.equal(await readFile(join(built, manifest.slice(1)), "utf8"), `${lines.join("\n")}\n`);
  let verified = false;
  for (const [tool, args] of [["sha256sum", ["-c"]], ["shasum", ["-a", "256", "-c"]]]) {
    try {
      execFileSync(tool, [...args, "manifest.sha256"], { cwd: directory, stdio: ["ignore", "ignore", "pipe"] });
      verified = true;
      break;
    } catch (error) {
      if (error.code !== "ENOENT") throw error;
    }
  }
  assert.ok(verified, "Neither sha256sum nor shasum could check downloads/manifest.sha256");
});

test("every install command the site shows downloads an archive from this build with the size overrides it needs", async () => {
  await publishedSizes();
  const books = new Set(packages.filter(({ sources }) => sources[0].startsWith(".agents/skills/")).map(({ name }) => name));
  for (const page of PAGES) {
    const shown = new Set();
    const { document } = parseHTML(await readFile(join(built, page, "index.html"), "utf8"));
    for (const element of document.querySelectorAll("pre code")) {
      const match = COMMAND.exec(element.textContent.trim());
      if (!match) continue;
      const name = packageName(match[2]);
      assert.ok(name, `${page || "/"} shows an install command outside the download catalog: ${match[2]}`);
      const size = measured[name];
      assert.equal(element.textContent.trim(), shownCommand(name),
        `${page || "/"}: ${name} must print the command this build derived from its published size (${numbers(size)})`);
      shown.add(name);
    }
    for (const card of document.querySelectorAll("#skill-list > li[data-entry-id]")) {
      const name = card.getAttribute("data-entry-id");
      assert.ok(archives[name], `${page || "/"} lists ${name} without a download archive`);
      const code = card.querySelector("code[id^='install-']");
      if (code) {
        const size = measured[name];
        const overrides = COMMAND.exec(code.textContent.trim())?.[1] ?? "";
        if (overrides) {
          assert.ok(SKILLS_CLI.overrides.SKILLS_DOWNLOAD_MAX_BYTES >= size.compressed * (1 + SKILLS_CLI.headroom)
            && SKILLS_CLI.overrides.SKILLS_EXTRACT_MAX_BYTES >= size.extracted * (1 + SKILLS_CLI.headroom),
          `${name}: the overrides must stay ${(SKILLS_CLI.headroom * 100)}% above the published size (${numbers(size)})`);
        } else {
          assert.ok(size.compressed <= SKILLS_CLI.downloadLimit && size.extracted <= SKILLS_CLI.extractLimit,
            `${name}: the published size (${numbers(size)}) exceeds a Skills CLI default limit `
            + `(download ${SKILLS_CLI.downloadLimit}, extract ${SKILLS_CLI.extractLimit}) but the card prints no override`);
        }
        assert.equal(Number(code.getAttribute("data-archive-bytes")), size.compressed, `${name}: the size behind the command must be the published archive size`);
        assert.equal(Number(code.getAttribute("data-extracted-bytes")), size.extracted, `${name}: the extracted size behind the command must be the published archive size`);
      } else {
        const manual = card.querySelector("[data-manual-install]");
        assert.ok(!manual || manual.querySelector('a[href$="#checkout-assisted-setup"]'),
          `${name} offers neither an install command nor the checkout route`);
      }
    }
    if (page.includes("agent-rules-books")) {
      assert.ok([...shown].some(name => books.has(name)), `${page} must show an Agent Rules Book install command`);
    }
  }
});

test("a package prints the same install command in the docs, the router and on the site", async () => {
  await publishedSizes();
  const router = "skills/super-ask-azhou/SKILL.md";
  for (const relative of DOCUMENTS) {
    const text = await readFile(join(root, relative), "utf8");
    for (const [printed, , url, yes] of text.matchAll(/((?:SKILLS_[A-Z_]+=\d+ )*)npx skills add (\S+) --agent codex( -y)?/g)) {
      if (url.includes("<")) continue;
      const name = packageName(url);
      assert.ok(name, `${relative} prints an install command outside the download catalog: ${url}`);
      assert.equal(printed, shownCommand(name, url, Boolean(yes)),
        `${relative}: ${name} must print the command this build derives from its published size (${numbers(measured[name])})`);
    }
  }
  const routerText = await readFile(join(root, router), "utf8");
  for (const { name } of packages.filter(({ name }) => downloads.overridesFor(name, measured[name]))) {
    assert.ok(routerText.includes(shownCommand(name, `${PUBLIC_SITE}${archives[name]}`, true)),
      `${router} must print the ${name} command with its overrides`);
  }
});

test("a package that outgrows the overrides stops the build with its measured size", () => {
  assert.equal(downloads.overridesFor("small", { compressed: 1_000, extracted: 2_000 }), null);
  assert.equal(downloads.overridesFor("at-the-limits", { compressed: SKILLS_CLI.downloadLimit, extracted: SKILLS_CLI.extractLimit }), null);
  assert.deepEqual(downloads.overridesFor("large", { compressed: 26_142_738, extracted: 32_593_104 }), SKILLS_CLI.overrides);
  assert.throws(() => downloads.overridesFor("grown", { compressed: 37_000_000, extracted: 32_593_104 }),
    /grown needs larger Skills CLI overrides: compressed 37000000 and extracted 32593104/);
});
