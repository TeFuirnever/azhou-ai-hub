import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const siteDir = join(dirname(fileURLToPath(import.meta.url)), "..");

function pngSize(file) {
  const buf = readFileSync(file);
  assert.equal(buf.subarray(0, 8).toString("hex"), "89504e470d0a1a0a", `Expected PNG signature in ${file}`);
  assert.equal(buf.subarray(12, 16).toString("ascii"), "IHDR", `Expected IHDR chunk in ${file}`);
  return {
    width: buf.readUInt32BE(16),
    height: buf.readUInt32BE(20),
  };
}

test("extracted Azhou cursor PNGs exist with 1x (32px) and 2x (64px) dimensions", () => {
  for (const name of ["arrow", "pointer", "text", "grab", "grabbing"]) {
    assert.deepEqual(pngSize(join(siteDir, "assets", "cursors", `${name}.png`)), { width: 32, height: 32 });
    assert.deepEqual(pngSize(join(siteDir, "assets", "cursors", `${name}@2x.png`)), { width: 64, height: 64 });
  }
});

function jpegSize(file) {
  const buf = readFileSync(file);
  assert.equal(buf[0], 0xff, `Expected JPEG SOI in ${file}`);
  assert.equal(buf[1], 0xd8, `Expected JPEG SOI in ${file}`);
  let offset = 2;
  while (offset < buf.length) {
    assert.equal(buf[offset], 0xff, `Invalid JPEG marker in ${file}`);
    while (buf[offset] === 0xff) offset += 1;
    const marker = buf[offset];
    offset += 1;
    if (marker === 0xd9 || marker === 0xda) break;
    const length = buf.readUInt16BE(offset);
    if ((marker >= 0xc0 && marker <= 0xc3) || (marker >= 0xc5 && marker <= 0xc7) ||
        (marker >= 0xc9 && marker <= 0xcb) || (marker >= 0xcd && marker <= 0xcf)) {
      return {
        height: buf.readUInt16BE(offset + 3),
        width: buf.readUInt16BE(offset + 5),
        bytes: buf.length,
      };
    }
    offset += length;
  }
  assert.fail(`Missing JPEG SOF frame in ${file}`);
}

test("Azhou avatar and Apple touch icon PNGs match their advertised sizes", () => {
  const artwork = join(siteDir, "..", "assets", "site");
  assert.deepEqual(pngSize(join(artwork, "azhou-avatar.png")), { width: 64, height: 64 });
  assert.deepEqual(pngSize(join(artwork, "apple-touch-icon.png")), { width: 180, height: 180 });
});

test("Site social preview and fallback JPEGs match advertised dimensions and size budgets", () => {
  const artwork = join(siteDir, "..", "assets", "site");
  const og = jpegSize(join(artwork, "og-workspace.jpg"));
  assert.deepEqual({ width: og.width, height: og.height }, { width: 1200, height: 630 });
  assert.ok(og.bytes <= 300_000, `og-workspace.jpg should stay under 300 KB, got ${og.bytes} bytes`);
  const fallback = jpegSize(join(artwork, "workspace-1672.jpg"));
  assert.deepEqual({ width: fallback.width, height: fallback.height }, { width: 1672, height: 941 });
  assert.ok(fallback.bytes <= 600_000, `workspace-1672.jpg should stay under 600 KB, got ${fallback.bytes} bytes`);
  const ghSocial = jpegSize(join(siteDir, "..", "assets", "github", "social-preview.jpg"));
  assert.deepEqual({ width: ghSocial.width, height: ghSocial.height }, { width: 1280, height: 640 });
  assert.ok(ghSocial.bytes < 1_000_000, `social-preview.jpg must stay under GitHub 1 MB limit, got ${ghSocial.bytes} bytes`);
});

test("homepage preserves required section anchors", () => {
  const home = readFileSync(join(siteDir, "_includes", "home.njk"), "utf8");
  for (const anchor of ["install", "cursor-theme", "capabilities", "sources"]) {
    assert.match(home, new RegExp(`id="${anchor}"`), `Missing anchor #${anchor} in home.njk`);
  }
});

test("site templates load zero external font stylesheets", () => {
  for (const template of ["base.njk", "home.njk"]) {
    const html = readFileSync(join(siteDir, "_includes", template), "utf8");
    const links = html.match(/<link\b[^>]*>/gi) ?? [];
    for (const tag of links) {
      assert.ok(!/fonts\.googleapis|fonts\.gstatic|font-faces|rel=["']stylesheet["'][^>]*https?:/i.test(tag),
        `Unexpected external font link in ${template}: ${tag}`);
    }
  }
});
