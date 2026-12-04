"use strict";

const skills = require("./skills");
const bookRules = require("./bookRules");

const CATALOG_ENTRY = /^- `([a-z0-9-]+)`/gm;

function catalogNames(markdown) {
  const names = Array.from(markdown.matchAll(CATALOG_ENTRY), ([, name]) => name);
  if (names.length === 0) {
    throw new Error("site/_data/downloads.js: the Agent Rules Books catalog lists no rules");
  }
  return names;
}

module.exports = () => {
  const rules = bookRules();
  const books = catalogNames(rules.en);
  if (catalogNames(rules.zh).join(" ") !== books.join(" ")) {
    throw new Error(
      "site/_data/downloads.js: the Agent Rules Books catalog differs between languages"
    );
  }
  const packages = [
    ...skills().map(({ name }) => ({ name, sources: ["LICENSE", `skills/${name}`] })),
    ...books.map((name) => ({ name, sources: [`.agents/skills/${name}`] })),
  ];
  if (new Set(packages.map(({ name }) => name)).size !== packages.length) {
    throw new Error("site/_data/downloads.js: two packages share a name");
  }
  return {
    manifest: "/downloads/manifest.sha256",
    archives: Object.fromEntries(
      packages.map(({ name }) => [name, `/downloads/${name}.tgz`])
    ),
    packages,
  };
};
