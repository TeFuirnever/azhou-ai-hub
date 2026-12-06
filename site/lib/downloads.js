"use strict";

const { execFileSync } = require("node:child_process");
const { createHash } = require("node:crypto");
const { mkdir, lstat, readFile, unlink, writeFile } = require("node:fs/promises");
const { join } = require("node:path");

const ARCHIVE_NAME = /^[a-z0-9-]+\.tgz$/;
const CATALOG_ENTRY = /^- `([a-z0-9-]+)`/gm;
const MANIFEST = "manifest.sha256";
const TAR_OUTPUT = { maxBuffer: 256 * 1024 * 1024 };
const SKILLS_CLI = Object.freeze({
  downloadLimit: 10_485_760,
  extractLimit: 26_214_400,
  entryLimit: 1000,
  overrides: Object.freeze({ SKILLS_DOWNLOAD_MAX_BYTES: 40_000_000, SKILLS_EXTRACT_MAX_BYTES: 40_000_000 }),
  headroom: 0.1,
  basis: "skills 1.10.0, published 2026-12-02, caps a download and its extraction at these byte counts; 1.9.1 caps the download too; "
    + "1.10.1 counts every archive entry, files and directories alike, in list-state.mjs incrementEntry and extractTar (SKILLS_EXTRACT_MAX_FILES)",
});

let listed;
const sizes = new Map();

function catalogNames(markdown) {
  const names = Array.from(markdown.matchAll(CATALOG_ENTRY), ([, name]) => name);
  if (names.length === 0) {
    throw new Error("site/lib/downloads.js: the Agent Rules Books catalog lists no rules");
  }
  return names;
}

function catalog() {
  if (listed) return listed;
  const rules = require("../_data/bookRules")();
  const books = catalogNames(rules.en);
  if (catalogNames(rules.zh).join(" ") !== books.join(" ")) {
    throw new Error("site/lib/downloads.js: the Agent Rules Books catalog differs between languages");
  }
  const packages = [
    ...require("../_data/skills")().map(({ name }) => ({ name, sources: ["LICENSE", `skills/${name}`] })),
    ...books.map((name) => ({ name, sources: [`packages/agent-rules-books/skills/${name}`] })),
  ];
  if (new Set(packages.map(({ name }) => name)).size !== packages.length) {
    throw new Error("site/lib/downloads.js: two packages share a name");
  }
  listed = {
    manifest: `/downloads/${MANIFEST}`,
    archives: Object.fromEntries(packages.map(({ name }) => [name, `/downloads/${name}.tgz`])),
    packages,
  };
  return listed;
}

function overridesFor(name, size) {
  if (!(size.entries <= SKILLS_CLI.entryLimit)) {
    throw new Error(
      `site/lib/downloads.js: ${name} has ${size.entries} archive entries, above the ${SKILLS_CLI.entryLimit} that Skills CLI extracts `
      + `by default (SKILLS_EXTRACT_MAX_FILES); ${SKILLS_CLI.basis}`
    );
  }
  if (size.compressed <= SKILLS_CLI.downloadLimit && size.extracted <= SKILLS_CLI.extractLimit) return null;
  const measured = [
    ["SKILLS_DOWNLOAD_MAX_BYTES", size.compressed],
    ["SKILLS_EXTRACT_MAX_BYTES", size.extracted],
  ];
  const tight = measured.filter(([key, bytes]) => SKILLS_CLI.overrides[key] < bytes * (1 + SKILLS_CLI.headroom));
  if (tight.length) {
    throw new Error(
      `site/lib/downloads.js: ${name} needs larger Skills CLI overrides: compressed ${size.compressed} and extracted `
      + `${size.extracted} bytes leave less than ${SKILLS_CLI.headroom * 100}% under ${tight.map(([key]) => key).join(" and ")} `
      + `(${SKILLS_CLI.basis})`
    );
  }
  return { ...SKILLS_CLI.overrides };
}

function commandFor(overrides, archive, { yes = false } = {}) {
  const prefix = Object.entries(overrides ?? {}).map(([key, value]) => `${key}=${value}`).join(" ");
  return `${prefix ? `${prefix} ` : ""}npx skills add ${archive} --agent codex${yes ? " -y" : ""}`;
}

async function publish({ repository, directory }) {
  const { archives, packages } = catalog();
  await mkdir(directory, { recursive: true });
  const digests = [];
  sizes.clear();
  for (const { name, sources } of packages) {
    const archive = `${name}.tgz`;
    const file = join(directory, archive);
    try {
      execFileSync("git", ["archive", "--format=tar.gz", `--output=${file}`, "HEAD", ...sources], { cwd: repository });
    } catch (error) {
      throw new Error(`Cannot package ${name} for download: ${String(error.stderr || error.message).trim()}`, { cause: error });
    }
    const bytes = await readFile(file);
    const size = {
      compressed: bytes.length,
      entries: execFileSync("tar", ["-tzf", file], TAR_OUTPUT).toString().split("\n").filter(Boolean).length,
      extracted: execFileSync("tar", ["-xOzf", file], TAR_OUTPUT).length,
    };
    overridesFor(name, size);
    sizes.set(name, size);
    digests.push(`${createHash("sha256").update(bytes).digest("hex")}  ${archive}`);
  }
  const expected = new Set(packages.map(({ name }) => `${name}.tgz`));
  const previous = await readFile(join(directory, MANIFEST), "utf8").catch(error => {
    if (error.code !== "ENOENT") throw error;
    return "";
  });
  for (const [, digest, file] of previous.matchAll(/^([0-9a-f]{64})  ([^/\s]+)$/gm)) {
    if (expected.has(file) || !ARCHIVE_NAME.test(file)) continue;
    const retired = join(directory, file);
    const regular = await lstat(retired).then(entry => entry.isFile(), error => {
      if (error.code !== "ENOENT") throw error;
      return false;
    });
    if (regular && createHash("sha256").update(await readFile(retired)).digest("hex") === digest) await unlink(retired);
  }
  await writeFile(join(directory, MANIFEST), `${digests.join("\n")}\n`);
  return { archives, sizes: Object.fromEntries(sizes) };
}

module.exports = {
  SKILLS_CLI,
  catalog,
  commandFor,
  overridesFor,
  publish,
  overrides: name => (sizes.has(name) ? overridesFor(name, sizes.get(name)) : null),
  command(name) {
    const overrides = sizes.has(name) ? overridesFor(name, sizes.get(name)) : null;
    return commandFor(overrides, `${require("../_data/site").siteUrl}${catalog().archives[name]}`);
  },
};
