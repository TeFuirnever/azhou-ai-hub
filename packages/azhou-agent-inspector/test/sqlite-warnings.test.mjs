import { test } from "node:test";
import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { isSqliteExperimentalWarning, loadSqlite } from "../plugins/zcode/scripts/lib/sqlite.mjs";

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), "..");
const PLUGIN = path.join(ROOT, "plugins", "zcode");

function createDisposableDb(dir) {
  const dbFile = path.join(dir, "usage.sqlite");
  return loadSqlite().then(({ DatabaseSync }) => {
    const db = new DatabaseSync(dbFile);
    const now = Date.now();
    db.exec(`
      CREATE TABLE session (id TEXT PRIMARY KEY, directory TEXT, time_created INTEGER, time_updated INTEGER, time_deleted INTEGER);
      CREATE TABLE model_usage (
        id TEXT PRIMARY KEY, session_id TEXT, turn_id TEXT, query_source TEXT,
        provider_id TEXT, model_id TEXT, status TEXT,
        started_at INTEGER, first_token_at INTEGER, completed_at INTEGER, time_to_first_token_ms INTEGER,
        input_tokens INTEGER, output_tokens INTEGER, reasoning_tokens INTEGER, cache_read_input_tokens INTEGER);
      CREATE TABLE turn_usage (session_id TEXT, turn_id TEXT, status TEXT, completed_at INTEGER, started_at INTEGER);
    `);
    db.prepare("INSERT INTO session VALUES (?, ?, ?, ?, NULL)").run("s-warn", dir, now, now);
    db.prepare(
      "INSERT INTO model_usage VALUES (?, ?, ?, 'main_turn', 'p', 'm', 'completed', ?, ?, ?, 400, 100, 200, 0, 0)"
    ).run("u1", "s-warn", "t-warn", now - 2000, now - 1500, now - 500);
    db.close();
    return dbFile;
  });
}

test("isSqliteExperimentalWarning matches only SQLite experimental notices", () => {
  assert.equal(
    isSqliteExperimentalWarning({ name: "ExperimentalWarning", message: "SQLite is an experimental feature and might change at any time" }),
    true
  );
  assert.equal(
    isSqliteExperimentalWarning({ name: "ExperimentalWarning", message: "Import assertions are experimental" }),
    false
  );
  assert.equal(
    isSqliteExperimentalWarning({ name: "DeprecationWarning", message: "SQLite legacy API" }),
    false
  );
});

test("loadSqlite preserves pre-existing warning listeners and filters only SQLite ExperimentalWarning", async () => {
  const seen = [];
  const listener = (w) => seen.push(w);
  const origEmit = process.emit;
  process.on("warning", listener);
  try {
    const { DatabaseSync } = await loadSqlite();
    assert.equal(typeof DatabaseSync, "function");
    assert.ok(process.listeners("warning").includes(listener));
    assert.equal(process.emit, origEmit);

    process.emitWarning("unrelated custom notice", "DeprecationWarning");
    await new Promise((r) => setTimeout(r, 20));
    assert.ok(seen.some((w) => w.name === "DeprecationWarning" && w.message.includes("unrelated custom notice")));
  } finally {
    process.removeListener("warning", listener);
  }
});

test("importing token-rate.mjs preserves caller warning listeners and unrelated warnings", async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "sqlite-warn-import-"));
  try {
    const dbFile = await createDisposableDb(tmp);
    const seen = [];
    const listener = (w) => seen.push(w.message);
    process.on("warning", listener);
    try {
      process.env.ZCODE_USAGE_DB = dbFile;
      await import(pathToFileURL(path.join(PLUGIN, "scripts", "token-rate.mjs")).href + "?warn=" + Date.now());
      assert.ok(process.listeners("warning").includes(listener));
      process.emitWarning("unrelated import notice", "CustomWarning");
      await new Promise((r) => setTimeout(r, 20));
      assert.ok(seen.includes("unrelated import notice"));
    } finally {
      process.removeListener("warning", listener);
    }
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("CLI, doctor, and overlay entry points preserve unrelated warnings with disposable input", async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "sqlite-warn-cli-"));
  try {
    const dbFile = await createDisposableDb(tmp);
    const preload = path.join(tmp, "preload.mjs");
    fs.writeFileSync(
      preload,
      "process.on('warning', (w) => process.stderr.write('LISTENER:' + w.name + ':' + w.message + '\\n'));\n" +
        "setTimeout(() => process.emitWarning('unrelated runtime warning', 'CustomNotice'), 10);\n",
      "utf8"
    );
    const stateFile = path.join(tmp, "state.json");
    fs.writeFileSync(
      stateFile,
      JSON.stringify({ sessionId: "s-warn", cwd: tmp, ts: Date.now(), promptTs: Date.now() }),
      "utf8"
    );
    const baseEnv = {
      ...process.env,
      HOME: tmp,
      USERPROFILE: tmp,
      ZCODE_USAGE_DB: dbFile,
      TPS_MONITOR_STATE_FILE: stateFile,
      TPS_MONITOR_SESSIONS_DIR: path.join(tmp, "sessions"),
      TPS_MONITOR_OVERLAY_PID: path.join(tmp, "overlay.pid"),
    };

    const rateRes = spawnSync(
      process.execPath,
      ["--import", pathToFileURL(preload).href, "-e",
       `import(${JSON.stringify(pathToFileURL(path.join(PLUGIN, "scripts", "token-rate.mjs")).href)}).then(() => new Promise((r) => setTimeout(r, 60)));`],
      { env: baseEnv, encoding: "utf8" }
    );
    assert.equal(rateRes.status, 0, rateRes.stderr);
    assert.ok(rateRes.stderr.includes("LISTENER:CustomNotice:unrelated runtime warning"), rateRes.stderr);

    const cliRes = spawnSync(
      process.execPath,
      [path.join(PLUGIN, "scripts", "token-rate.mjs"), "--json"],
      { env: baseEnv, encoding: "utf8" }
    );
    assert.equal(cliRes.status, 0, cliRes.stderr);
    const parsedCli = JSON.parse(cliRes.stdout);
    assert.equal(parsedCli.session.totalOutput, 200);
    assert.equal(parsedCli.latest.outputTokens, 200);

    const docRes = spawnSync(
      process.execPath,
      ["--import", pathToFileURL(preload).href, path.join(PLUGIN, "scripts", "doctor.mjs")],
      { env: baseEnv, encoding: "utf8" }
    );
    assert.equal(docRes.status, 0, docRes.stderr + docRes.stdout);
    assert.ok(docRes.stderr.includes("LISTENER:CustomNotice:unrelated runtime warning"), docRes.stderr);

    const serverRes = spawnSync(
      process.execPath,
      ["--import", pathToFileURL(preload).href, "-e",
       `import(${JSON.stringify(pathToFileURL(path.join(PLUGIN, "dashboard", "overlay", "server.mjs")).href)}); setTimeout(() => process.exit(0), 150);`],
      { env: baseEnv, encoding: "utf8" }
    );
    assert.equal(serverRes.status, 0, serverRes.stderr);
    assert.ok(serverRes.stderr.includes("LISTENER:CustomNotice:unrelated runtime warning"), serverRes.stderr);
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});
