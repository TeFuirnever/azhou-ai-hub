import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdir, mkdtemp, readdir, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";
import { parseHTML } from "linkedom";
import downloads from "../_data/downloads.js";
import site from "../_data/site.js";
import { startBuiltSite } from "../test-support/built-site.mjs";

const root = fileURLToPath(new URL("../../", import.meta.url));
const built = join(root, "site/_site");
const directory = join(built, "downloads");
const { archives, manifest, packages } = downloads();
const git = args => execFileSync("git", args, { cwd: root });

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

test("every install command the site shows downloads an archive from this build", async () => {
  const books = new Set(packages.filter(({ sources }) => sources[0].startsWith(".agents/skills/")).map(({ name }) => name));
  for (const page of ["", "zh/", "skills/", "zh/skills/", "agent-rules-books/", "zh/agent-rules-books/"]) {
    const shown = new Set();
    const { document } = parseHTML(await readFile(join(built, page, "index.html"), "utf8"));
    for (const element of document.querySelectorAll("pre code")) {
      const match = /^npx skills add (\S+) --agent codex$/.exec(element.textContent.trim());
      if (!match) continue;
      const name = packages.find(({ name }) => `${site.siteUrl}${archives[name]}` === match[1])?.name;
      assert.ok(name, `${page || "/"} shows an install command outside the download catalog: ${match[1]}`);
      shown.add(name);
    }
    for (const card of document.querySelectorAll("#skill-list > li[data-entry-id]")) {
      const name = card.getAttribute("data-entry-id");
      assert.ok(archives[name], `${page || "/"} lists ${name} without a download archive`);
      const manual = card.querySelector("[data-manual-install]");
      if (manual && !manual.querySelector("code[id^='install-']")) {
        assert.ok(manual.querySelector('a[href$="#checkout-assisted-setup"]'),
          `${name} offers neither an install command nor the checkout route`);
      }
    }
    if (page.includes("agent-rules-books")) {
      assert.ok([...shown].some(name => books.has(name)), `${page} must show an Agent Rules Book install command`);
    }
  }
});
