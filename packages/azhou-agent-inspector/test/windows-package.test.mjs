import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { cpSync, existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));
const json = (path) => JSON.parse(readFileSync(path, "utf8"));

test("marketplace paths identify independently copied Codex and ZCode plugin packages", () => {
  const temp = mkdtempSync(join(tmpdir(), "workbench-package-"));
  try {
    const fixtures = [
      { marketplace: ".agents/plugins/marketplace.json", manifest: ".codex-plugin/plugin.json", source: entry => entry.source.path },
      { marketplace: "marketplace.json", manifest: ".zcode-plugin/plugin.json", source: entry => entry.source },
    ];
    for (const fixture of fixtures) {
      const catalog = json(join(root, fixture.marketplace));
      const entry = catalog.plugins.find(item => item.name === "azhou-agent-inspector");
      assert.ok(entry);
      const source = resolve(root, fixture.source(entry));
      assert.ok(source.startsWith(join(root, "plugins") + "/") || source.startsWith(join(root, "plugins") + "\\"));
      const destination = join(temp, fixture.manifest.startsWith(".codex") ? "codex" : "zcode");
      cpSync(source, destination, { recursive: true });
      const manifest = json(join(destination, fixture.manifest));
      assert.equal(manifest.name, entry.name);
      assert.ok(existsSync(join(destination, "skills", "azhou-workbench", "SKILL.md")));
      assert.ok(existsSync(join(destination, ".mcp.json")));
      if (fixture.manifest.startsWith(".zcode")) {
        assert.ok(existsSync(join(destination, manifest.extension.main)));
        assert.ok(existsSync(join(destination, "dashboard", "overlay.ps1")));
      } else {
        const mcp = json(join(destination, ".mcp.json")).mcpServers["azhou-agent-inspector"];
        assert.equal(mcp.command, "python3");
        const result = execFileSync(process.env.WORKBENCH_TEST_PYTHON || "python3", ["-B", ...mcp.args], {
          cwd: destination,
          input: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/list" }) + "\n",
          encoding: "utf8",
        });
        assert.ok(JSON.parse(result).result.tools.some(tool => tool.name === "session_performance"));
      }
    }
  } finally {
    rmSync(temp, { recursive: true, force: true });
  }
});
