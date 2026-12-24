import assert from "node:assert/strict";
import { execFileSync, spawn, spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync } from "node:fs";
import { appendFile, lstat, mkdir, mkdtemp, readdir, readFile, realpath, rm, stat, symlink, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { delimiter, dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";
import { parseHTML } from "../lib/dom.cjs";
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
const DOCUMENTED_INSTALL = /((?:SKILLS_[A-Z_]+=\d+ )*)npx skills(?:@1\.11\.0)? add (\S+) --agent codex((?: --project)?(?: --no-gitignore)? -y)?/g;
const ANY_COMMAND = /^((?:SKILLS_[A-Z_]+=\d+ )*)npx skills (add|check|update|remove|list)\b(.*)$/;
const PIN_COMMAND = /npx skills add TeFuirnever\/azhou-ai-hub@<full-commit-hash> --skill [a-z0-9-]+ --agent codex/;
const THIRD_PARTY_OFFER = "find-skills";
const PIN_FAILURE = "SKILLS_GIT_CLONE_FAILED";
const NEARBY_LINES = 8;
const PAGES = ["", "zh/", "skills/", "zh/skills/", "agent-rules-books/", "zh/agent-rules-books/"];
const DOCUMENTS = [
  "README.md", "README.zh-CN.md", "docs/installation.md",
  "docs/agent-rules-books.md", "docs/agent-rules-books.zh-CN.md", "skills/super-ask-azhou/SKILL.md",
];
const git = args => execFileSync("git", args, { cwd: root });
const numbers = size => `compressed ${size.compressed}, extracted ${size.extracted}, entries ${size.entries}`;
const escaped = text => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const prefixFor = name => Object.entries(downloads.overridesFor(name, measured[name]) ?? {}).map(([key, value]) => `${key}=${value}`).join(" ");
const nearby = (lines, index) => lines.slice(Math.max(0, index - NEARBY_LINES), index + NEARBY_LINES + 1).join("\n");
const builtPages = async t => {
  const server = await startBuiltSite();
  t.after(() => server.close());
  return Promise.all(PAGES.map(async page => [page, parseHTML(await readFile(join(built, page, "index.html"), "utf8")).document]));
};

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

async function unpackedEntries(folder) {
  let entries = 0;
  for (const entry of await readdir(folder, { withFileTypes: true })) {
    entries += 1 + (entry.isDirectory() ? await unpackedEntries(join(folder, entry.name)) : 0);
  }
  return entries;
}

function packageName(url) {
  return Object.keys(archives).find(name => [`${site.siteUrl}${archives[name]}`, `${PUBLIC_SITE}${archives[name]}`].includes(url));
}

function shownCommand(name, url = `${site.siteUrl}${archives[name]}`, yes = false) {
  const command = downloads.commandFor(downloads.overridesFor(name, measured[name]), url, { yes });
  return yes ? command.replace("npx skills add ", "npx skills@1.11.0 add ")
    .replace(" --agent codex -y", " --agent codex --project --no-gitignore -y") : command;
}

async function measureSizes(from) {
  const sizes = {};
  const unpacked = await mkdtemp(join(tmpdir(), "azhou-downloads-"));
  try {
    for (const { name } of packages) {
      const file = join(from, `${name}.tgz`);
      const target = join(unpacked, name);
      await mkdir(target);
      execFileSync("tar", ["-xzf", file, "-C", target]);
      let extracted = 0;
      for (const path of await unpackedFiles(target)) extracted += (await readFile(join(target, path))).length;
      sizes[name] = { compressed: (await stat(file)).size, entries: await unpackedEntries(target), extracted };
    }
  } finally {
    await rm(unpacked, { recursive: true, force: true });
  }
  return sizes;
}

let measured, measuring;
const publishedSizes = () => measuring ??= measureSizes(directory).then(sizes => {
  measured = sizes;
  return sizes;
});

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
  const books = new Set(packages.filter(({ sources }) => sources[0].startsWith("packages/agent-rules-books/skills/")).map(({ name }) => name));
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

test("a skill card explains the size overrides exactly when its package is above a Skills CLI limit, naming only the two default limits", async () => {
  await publishedSizes();
  const limits = [SKILLS_CLI.downloadLimit, SKILLS_CLI.extractLimit].map(limit => `${Math.round(limit / 1_048_576)} MB`);
  const above = new Set(packages.filter(({ name }) => downloads.overridesFor(name, measured[name])).map(({ name }) => name));
  for (const page of PAGES) {
    const { document } = parseHTML(await readFile(join(built, page, "index.html"), "utf8"));
    const manuals = [...document.querySelectorAll("details[data-manual-install]")];
    assert.equal(document.querySelectorAll("[data-install-overrides]").length,
      manuals.filter(manual => above.has(manual.getAttribute("data-manual-install"))).length,
      `${page || "/"}: exactly the cards of the packages above a Skills CLI limit explain the overrides`);
    for (const manual of manuals) {
      const name = manual.getAttribute("data-manual-install");
      const note = manual.querySelector("[data-install-overrides]");
      if (!above.has(name)) {
        assert.equal(note, null, `${page || "/"}: ${name} is within every Skills CLI limit, so its card must not explain overrides`);
        continue;
      }
      assert.ok(note, `${page || "/"}: ${name} is above a Skills CLI limit, so its card must explain the overrides`);
      assert.deepEqual(note.textContent.match(/\d+ MB/g), limits,
        `${page || "/"}: ${name}: the note may state only Skills CLI's default download and extraction limits`);
      assert.ok(note.textContent.includes("npx skills check"), `${page || "/"}: ${name}: the note must keep the reminder for check`);
      assert.ok(note.textContent.includes("npx skills update --project"), `${page || "/"}: ${name}: the update reminder must name its scope`);
    }
  }
});

test("a package prints the same install command in the docs, the router and on the site", async () => {
  await publishedSizes();
  const router = "skills/super-ask-azhou/SKILL.md";
  for (const relative of DOCUMENTS) {
    const text = await readFile(join(root, relative), "utf8");
    for (const [printed, , url, yes] of text.matchAll(DOCUMENTED_INSTALL)) {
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
  assert.equal(downloads.overridesFor("small", { compressed: 1_000, extracted: 2_000, entries: 1 }), null);
  assert.equal(downloads.overridesFor("at-the-limits", { compressed: SKILLS_CLI.downloadLimit, extracted: SKILLS_CLI.extractLimit, entries: SKILLS_CLI.entryLimit }), null);
  assert.deepEqual(downloads.overridesFor("large", { compressed: 26_142_738, extracted: 32_593_104, entries: 717 }), SKILLS_CLI.overrides);
  assert.throws(() => downloads.overridesFor("grown", { compressed: 37_000_000, extracted: 32_593_104, entries: 717 }),
    /grown needs larger Skills CLI overrides: compressed 37000000 and extracted 32593104/);
});

test("an archive with more entries than Skills CLI extracts stops the build, and so does a size the build did not count", () => {
  const crowded = entries => ({ compressed: 1_000, extracted: 2_000, entries });
  assert.equal(downloads.overridesFor("full", crowded(SKILLS_CLI.entryLimit)), null);
  assert.throws(() => downloads.overridesFor("crowded", crowded(SKILLS_CLI.entryLimit + 1)),
    new RegExp(`crowded has ${SKILLS_CLI.entryLimit + 1} archive entries.*\\(SKILLS_EXTRACT_MAX_FILES\\)`));
  assert.throws(() => downloads.overridesFor("uncounted", { compressed: 1_000, extracted: 2_000 }), /uncounted has undefined archive entries/);
});

test("the build counts every file and directory of each archive it publishes, and the largest stays within what Skills CLI extracts", async t => {
  const output = await mkdtemp(join(tmpdir(), "azhou-entries-"));
  t.after(() => rm(output, { recursive: true, force: true }));
  const { sizes } = await downloads.publish({ repository: root, directory: output });
  const counted = await measureSizes(output);
  let largest = ["", 0];
  for (const { name } of packages) {
    assert.equal(sizes[name].entries, counted[name].entries, `${name}: the build must count the entries the way Skills CLI does`);
    if (sizes[name].entries > largest[1]) largest = [name, sizes[name].entries];
  }
  assert.ok(largest[1] <= SKILLS_CLI.entryLimit,
    `${largest[0]} has ${largest[1]} archive entries, above the ${SKILLS_CLI.entryLimit} that Skills CLI extracts by default (SKILLS_EXTRACT_MAX_FILES)`);
});

function commandTarget(action, rest) {
  if (action === "add") return packageName(rest.trim().split(/\s+/)[0]);
  const name = /\s--(?:project|global)\s([a-z0-9-]+)(?:\s|$)/.exec(rest)?.[1];
  return archives[name] ? name : undefined;
}

test("every documented command that downloads an over-limit package again carries its size overrides", async () => {
  await publishedSizes();
  const guide = await readFile(join(root, "docs/installation.md"), "utf8");
  for (const [name, size] of Object.entries(measured)) {
    const prefix = prefixFor(name);
    if (!prefix) continue;
    for (const action of ["check", "update"]) {
      assert.match(guide, new RegExp(`^${escaped(prefix)} npx skills ${action} --project ${name}$`, "m"),
        `docs/installation.md must print ${action} for ${name} with its size overrides (${numbers(size)})`);
    }
  }
  for (const relative of DOCUMENTS) {
    const lines = (await readFile(join(root, relative), "utf8")).split("\n");
    for (const [index, line] of lines.entries()) {
      const match = ANY_COMMAND.exec(line.trim());
      if (!match || !["add", "check", "update"].includes(match[2])) continue;
      const name = commandTarget(match[2], match[3]);
      if (!name || !downloads.overridesFor(name, measured[name])) continue;
      assert.equal(match[1].trim(), prefixFor(name),
        `${relative}:${index + 1}: ${match[2]} downloads ${name} again, so it needs the size overrides`);
    }
  }
});

test("every npx skills update that the docs or a page mentions names its scope, and the project-wide update keeps --project", async t => {
  const sources = (await builtPages(t)).map(([page, document]) => [page || "/", document.querySelector("main")?.textContent ?? ""]);
  for (const relative of DOCUMENTS) sources.push([relative, await readFile(join(root, relative), "utf8")]);
  let wide = false;
  for (const [label, text] of sources) {
    for (const match of text.matchAll(/npx skills update((?: --?[\w-]+| [\w./:@=-]+)*)/g)) {
      const options = match[1].trim().split(/\s+/).filter(Boolean);
      const at = `${label}:${text.slice(0, match.index).split("\n").length}`;
      assert.ok(options.some(option => ["--project", "-p", "--global", "-g"].includes(option)),
        `${at}: npx skills update${match[1]} must name --project or --global`);
      wide ||= label === "docs/installation.md" && options.join(" ") === "--project -y";
    }
  }
  assert.ok(wide, "docs/installation.md must print the project-wide update as npx skills update --project -y");
});

test("every entry that prints the interactive install command also names the installer's third-party skill offer", async t => {
  for (const [page, document] of await builtPages(t)) {
    assert.doesNotMatch(document.querySelector("main")?.textContent ?? document.documentElement.textContent, /<\/?(?:a|code|em|p|pre|span|strong)\b[^>]*>/,
      `${page || "/"}: markup in the install notes must render, not print as text`);
    for (const code of document.querySelectorAll("pre code")) {
      const match = COMMAND.exec(code.textContent.trim());
      if (!match || match[3]) continue;
      const scope = code.closest("details") ?? code.closest("article") ?? document;
      assert.ok(scope.textContent.includes(THIRD_PARTY_OFFER),
        `${page || "/"}: the block that prints the interactive command for ${packageName(match[2])} must name the ${THIRD_PARTY_OFFER} offer`);
    }
  }
  for (const relative of DOCUMENTS) {
    const lines = (await readFile(join(root, relative), "utf8")).split("\n");
    for (const [index, line] of lines.entries()) {
      for (const [, , url, yes] of line.matchAll(/((?:SKILLS_[A-Z_]+=\d+ )*)npx skills add (\S+) --agent codex( -y)?/g)) {
        if (yes || url.includes("<")) continue;
        assert.ok(nearby(lines, index).includes(THIRD_PARTY_OFFER),
          `${relative}:${index + 1}: the interactive command for ${packageName(url)} needs the ${THIRD_PARTY_OFFER} offer within ${NEARBY_LINES} lines`);
      }
    }
  }
});

test("every place that prints the revision-pinning command says how that download can fail", async t => {
  for (const [page, document] of await builtPages(t)) {
    const text = document.querySelector("article")?.textContent ?? "";
    if (!PIN_COMMAND.test(text)) continue;
    assert.ok(text.includes(PIN_FAILURE), `${page || "/"}: the pinned-revision command needs its failure mode (${PIN_FAILURE})`);
  }
  for (const relative of DOCUMENTS) {
    const lines = (await readFile(join(root, relative), "utf8")).split("\n");
    for (const [index, line] of lines.entries()) {
      if (!PIN_COMMAND.test(line)) continue;
      assert.ok(nearby(lines, index).includes(PIN_FAILURE),
        `${relative}:${index + 1}: the pinned-revision command needs its failure mode (${PIN_FAILURE}) within ${NEARBY_LINES} lines`);
    }
  }
});

test("the guide and the router guard the non-interactive install command with a real-path check", async () => {
  const guarded = new Set();
  for (const relative of DOCUMENTS) {
    const lines = (await readFile(join(root, relative), "utf8")).split("\n");
    for (const [index, line] of lines.entries()) {
      for (const [printed, , url, yes] of line.matchAll(DOCUMENTED_INSTALL)) {
        if (!yes) continue;
        guarded.add(relative);
        assert.ok(printed.includes("npx skills@1.11.0 add ") && printed.endsWith(" --project --no-gitignore -y"),
          `${relative}:${index + 1}: the non-interactive command must pin the CLI and preserve project scope and .gitignore`);
        const context = nearby(lines, index);
        assert.match(context, /real path/i,
          `${relative}:${index + 1}: the non-interactive command for ${url} needs its real-path check within ${NEARBY_LINES} lines`);
        assert.match(context, /symbolic links?|symlinks?/i,
          `${relative}:${index + 1}: the real-path check for ${url} must follow symbolic links`);
        assert.match(context, /skills-lock\.json/,
          `${relative}:${index + 1}: the real-path check for ${url} must cover the lock file the command rewrites`);
      }
    }
  }
  for (const relative of ["docs/installation.md", "skills/super-ask-azhou/SKILL.md"]) {
    assert.ok(guarded.has(relative), `${relative} must print the non-interactive command it guards`);
  }
});

test("the agent procedure reports how an existing copy differs before it is reused", async () => {
  const guide = await readFile(join(root, "docs/installation.md"), "utf8");
  const step = guide.split("\n").find(line => /^\d+\. .*\bsame-named copy\b/.test(line));
  assert.ok(step, "docs/installation.md must keep the agent step that looks for a same-named copy");
  assert.match(step, /differs|differences/, "the step must ask how the copy differs from the published package");
  assert.match(step, /only after .*host loads/, "the step must reuse the copy only after the host loads it");
});

test("the try-it note on the home page sends each host to its install route first", async t => {
  for (const [page, document] of await builtPages(t)) {
    if (!["", "zh/"].includes(page)) continue;
    const zh = page === "zh/";
    const note = [...document.querySelectorAll("details")]
      .find(details => details.firstElementChild?.textContent.trim() === (zh ? "安装后试一下" : "Try it after installing"));
    assert.ok(note, `${page || "/"}: the home page must keep the try-it note`);
    const text = note.textContent;
    const roster = document.querySelector("#host-coverage")?.textContent;
    assert.ok(roster, "keep the list of Hub targets separate from the Ask Azhou example");
    assert.match(text, zh ? /自测/ : /self-check/i);
    assert.doesNotMatch(roster, /Claude/i);
    for (const host of ["ChatGPT Desktop", "ZCode", "Antigravity Desktop", "Pi"]) {
      assert.ok(roster.includes(host) && !text.includes(host), `${page || "/"}: the Hub roster alone should name ${host}`);
    }
    assert.ok(note.querySelector('a[href$="docs/installation.md#choose-your-agent-host"]'),
      `${page || "/"}: the try-it note must link to the host table of the installation guide`);
    assert.match(text, zh ? /确认当前宿主能找到/ : /check that the host finds it/,
      `${page || "/"}: the try-it note must ask to confirm that the current host finds Ask Azhou`);
  }
});

test("the documented verification snippet verifies this build and cleans up after itself", async t => {
  const server = await startBuiltSite();
  t.after(() => server.close());
  const guide = await readFile(join(root, "docs/installation.md"), "utf8");
  const snippet = [...guide.matchAll(/~~~bash\n([\s\S]*?)\n~~~/g)].map(([, body]) => body)
    .find(body => body.includes("downloads/manifest.sha256") && body.includes("diff -r"));
  assert.ok(snippet, "docs/installation.md must keep the archive comparison snippet");
  const home = await mkdtemp(join(tmpdir(), "azhou-snippet-"));
  t.after(() => rm(home, { recursive: true, force: true }));
  const [scratch, project, unpacked, bin] = [join(home, "tmp"), join(home, "project"), join(home, "unpacked"), join(home, "bin")];
  for (const dir of [scratch, project, unpacked, bin]) await mkdir(dir);
  execFileSync("tar", ["-xzf", join(directory, "super-ask-azhou.tgz"), "-C", unpacked]);
  const mktemp = spawnSync("sh", ["-c", "command -v mktemp"], { encoding: "utf8" }).stdout.trim();
  assert.ok(mktemp, "mktemp must be on PATH");
  await writeFile(join(bin, "mktemp"), `#!/bin/sh\nexec "${mktemp}" -d "$SNIPPET_TMP/tmp.XXXXXXXXXX"\n`, { mode: 0o755 });
  const script = join(home, "snippet.sh");
  await writeFile(script, `${snippet
    .replaceAll(PUBLIC_SITE, server.url().replace(/\/$/, ""))
    .replace("SKILLS_HOME=/absolute/path/to/installed/skills", `SKILLS_HOME=${join(unpacked, "skills")}`)}\n`);
  const run = path => new Promise(resolve => {
    const child = spawn("sh", ["-c", '. "$1"; echo "snippet status: $?"; echo "shell pwd: $(pwd)"; echo "WORK is ${WORK:-unset}"', "sh", script],
      { cwd: project, env: { ...process.env, SNIPPET_TMP: scratch, PATH: path } });
    let stdout = "";
    let stderr = "";
    child.stdout.on("data", chunk => { stdout += chunk; });
    child.stderr.on("data", chunk => { stderr += chunk; });
    child.on("close", status => resolve({ status, stdout, stderr, reported: stdout.match(/shell pwd: (.*)/)?.[1] }));
  });
  const onPath = (path, name) => spawnSync("sh", ["-c", `command -v ${name}`], { env: { ...process.env, PATH: path }, stdio: "ignore" }).status === 0;
  const without = `${bin}${delimiter}${(process.env.PATH ?? "").split(delimiter).filter(dir => !existsSync(join(dir, "sha256sum"))).join(delimiter)}`;
  const paths = [["the PATH as is", `${bin}${delimiter}${process.env.PATH}`]];
  if (["curl", "grep", "tar", "diff", "shasum"].every(tool => onPath(without, tool)) && !onPath(without, "sha256sum")) paths.push(["a PATH without sha256sum", without]);
  for (const [label, path] of paths) {
    const intact = await run(path);
    assert.equal(intact.status, 0, `${label}: ${intact.stderr}`);
    assert.match(intact.stdout, /snippet status: 0/, `${label}: ${intact.stdout}`);
    assert.match(intact.stdout, /^identical$/m, `${label}: ${intact.stdout}`);
    assert.equal(intact.reported && await realpath(intact.reported), await realpath(project), `${label}: the snippet must leave the shell where it was`);
    assert.match(intact.stdout, /WORK is unset/, `${label}: the snippet must not leave its variables in the shell`);
    assert.deepEqual(await readdir(scratch), [], `${label}: the snippet must remove its temp dir`);
  }
  await appendFile(join(unpacked, "skills", "super-ask-azhou", "SKILL.md"), "\nlocal edit\n");
  const edited = await run(paths[0][1]);
  assert.equal(edited.status, 0, edited.stderr);
  assert.match(edited.stdout, /snippet status: [1-9]/, edited.stdout);
  assert.doesNotMatch(edited.stdout, /^identical$/m);
  assert.deepEqual(await readdir(scratch), [], "the snippet must remove its temp dir after a failed comparison");
});

test("the first-install walkthrough names one Skills CLI version", async () => {
  const guide = await readFile(join(root, "docs/installation.md"), "utf8");
  const section = (guide.split("## First install in Codex\n")[1] ?? "").split("\n## ")[0];
  const versions = new Set([...section.matchAll(/Skills CLI (\d+\.\d+\.\d+)/g)].map(([, version]) => version));
  assert.equal(versions.size, 1, `the first-install walkthrough names ${versions.size} Skills CLI versions: ${[...versions].join(", ")}`);
});

test("a build that writes to another output directory keeps the archives, the manifest and the feeds with the pages and leaves other files alone", async t => {
  const home = await mkdtemp(join(tmpdir(), "azhou-output-"));
  t.after(() => rm(home, { recursive: true, force: true }));
  const output = join(home, "site-out");
  const retired = join(output, "downloads", "retired-skill.tgz");
  await mkdir(join(output, "downloads"), { recursive: true });
  await writeFile(retired, "an archive that the previous build published and this build no longer does");
  await writeFile(join(output, "downloads", "notes.txt"), "a file the site build did not make");
  await writeFile(join(output, "downloads", "manifest.sha256"),
    `${createHash("sha256").update(await readFile(retired)).digest("hex")}  retired-skill.tgz\n`);
  const shared = [join(directory, "manifest.sha256"), join(built, "library", "rss.xml")];
  const before = new Map(await Promise.all(shared.map(async file => [file, (await stat(file)).mtimeMs])));
  const published = join(home, "published");
  await downloads.publish({ repository: root, directory: published });
  execFileSync(process.execPath, [join(root, "site/node_modules/@11ty/eleventy/cmd.cjs"), "--output", output],
    { cwd: join(root, "site"), stdio: "pipe" });
  for (const file of ["index.html", "zh/index.html", "library/rss.xml", "library/agent.md", "pagefind/pagefind-entry.json",
    "downloads/manifest.sha256", ...packages.map(({ name }) => `downloads/${name}.tgz`)]) {
    assert.ok(existsSync(join(output, file)), `the chosen output directory must hold ${file}`);
  }
  const kept = join(output, "downloads", "notes.txt");
  assert.ok(existsSync(kept), "a build must keep the files in downloads/ that it did not generate");
  assert.equal(await readFile(kept, "utf8"), "a file the site build did not make");
  assert.equal(existsSync(retired), false, "an archive that the previous manifest listed and this build no longer publishes must be removed");
  assert.equal(await readFile(join(output, "downloads", "manifest.sha256"), "utf8"),
    await readFile(join(published, "manifest.sha256"), "utf8"), "the manifest must equal a publication of the same commit");
  for (const { name } of packages) {
    assert.ok((await readFile(join(output, "downloads", `${name}.tgz`))).equals(await readFile(join(published, `${name}.tgz`))),
      `${name}.tgz in the chosen output directory must equal the same commit published on its own`);
  }
  for (const [file, mtime] of before) {
    assert.equal((await stat(file)).mtimeMs, mtime, `${file} must not be rewritten by a build that writes elsewhere`);
  }
});

test("a build retires only the unchanged archive files its previous manifest published", async t => {
  const home = await mkdtemp(join(tmpdir(), "azhou-output-"));
  t.after(() => rm(home, { recursive: true, force: true }));
  const output = join(home, "site-out");
  const folder = join(output, "downloads");
  const elsewhere = join(home, "elsewhere");
  const stale = join(folder, "retired-skill.tgz");
  const link = join(folder, "linked.tgz");
  const userFiles = [
    [join(folder, "retired-dir.tgz", "keep.txt"), "the user turned an old archive path into a directory",
      "a directory at a retired archive's path must be kept with everything inside it"],
    [join(folder, "edited.tgz"), "the user replaced an old archive with a file of their own",
      "an archive whose bytes no longer match the previous manifest must be kept"],
    [join(folder, "notes.txt"), "a file whose name is not an archive", "a listed name that is not an archive must be kept"],
    [join(elsewhere, "real.tgz"), "a file of the user that lives outside the output directory",
      "what a listed symbolic link points to must not change"],
  ];
  await mkdir(dirname(userFiles[0][0]), { recursive: true });
  await mkdir(elsewhere);
  await writeFile(stale, "an archive that the previous build published and this build no longer does");
  for (const [file, text] of userFiles) await writeFile(file, text);
  await symlink(userFiles[3][0], link);
  const sha256 = async file => createHash("sha256").update(await readFile(file)).digest("hex");
  await writeFile(join(folder, "manifest.sha256"), [
    `${await sha256(stale)}  retired-skill.tgz`,
    `${"0".repeat(64)}  retired-dir.tgz`,
    `${"1".repeat(64)}  edited.tgz`,
    `${await sha256(userFiles[2][0])}  notes.txt`,
    `${await sha256(userFiles[3][0])}  linked.tgz`,
    `${"2".repeat(64)}  ..`,
  ].join("\n") + "\n");
  const published = join(home, "published");
  await downloads.publish({ repository: root, directory: published });
  execFileSync(process.execPath, [join(root, "site/node_modules/@11ty/eleventy/cmd.cjs"), "--output", output],
    { cwd: join(root, "site"), stdio: "pipe" });
  assert.equal(existsSync(stale), false, "an unchanged archive that the previous manifest listed and this build no longer publishes must be removed");
  for (const [file, text, message] of userFiles) {
    assert.ok(existsSync(file), message);
    assert.equal(await readFile(file, "utf8"), text, message);
  }
  assert.ok(existsSync(link) && (await lstat(link)).isSymbolicLink(), "a symbolic link at a retired archive's path must be left in place");
  for (const file of ["index.html", "zh/index.html", "downloads/manifest.sha256", ...packages.map(({ name }) => `downloads/${name}.tgz`)]) {
    assert.ok(existsSync(join(output, file)), `a listed name that is not an archive must not cost ${file}`);
  }
  assert.equal(await readFile(join(folder, "manifest.sha256"), "utf8"),
    await readFile(join(published, "manifest.sha256"), "utf8"), "the manifest must equal a publication of the same commit");
});
