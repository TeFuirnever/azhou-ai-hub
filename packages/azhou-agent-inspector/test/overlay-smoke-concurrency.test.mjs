import { test } from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const { DatabaseSync } = await import("node:sqlite");
const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), "..");
const OVERLAY_DIR = path.join(ROOT, "plugins", "zcode", "dashboard", "overlay");

function runNodeScript(scriptPath, cwd) {
  return new Promise((resolve, reject) => {
    const child = spawn(process.execPath, [scriptPath], {
      cwd,
      stdio: ["ignore", "pipe", "pipe"],
    });
    let stdout = "";
    let stderr = "";
    child.stdout.on("data", (d) => { stdout += d; });
    child.stderr.on("data", (d) => { stderr += d; });
    child.once("error", reject);
    child.once("exit", (code, signal) => resolve({ code, signal, stdout, stderr }));
  });
}

function spawnOverlayEphemeral(cwd, dbFile, pidFile) {
  return new Promise((resolve, reject) => {
    const child = spawn(
      process.execPath,
      [path.join(OVERLAY_DIR, "server.mjs"), "--port", "0", "--cwd", cwd],
      {
        env: {
          ...process.env,
          HOME: cwd,
          USERPROFILE: cwd,
          ZCODE_USAGE_DB: dbFile,
          TPS_MONITOR_STATE_FILE: path.join(cwd, "state.json"),
          TPS_MONITOR_SESSIONS_DIR: path.join(cwd, "sessions"),
          TPS_MONITOR_OVERLAY_PID: pidFile,
        },
        stdio: ["ignore", "pipe", "pipe"],
      }
    );
    let stdout = "";
    let stderr = "";
    let settled = false;
    const timer = setTimeout(() => {
      if (settled) return;
      settled = true;
      try { child.kill("SIGKILL"); } catch {}
      reject(new Error("overlay readiness timeout\nstdout: " + stdout + "\nstderr: " + stderr));
    }, 10000);
    child.stderr.on("data", (d) => { stderr += d; });
    child.stdout.on("data", (d) => {
      stdout += d;
      const match = stdout.match(/http:\/\/127\.0\.0\.1:(\d+)/);
      if (match && !settled) {
        settled = true;
        clearTimeout(timer);
        resolve({ child, url: match[0], port: Number(match[1]) });
      }
    });
    child.once("exit", (code, signal) => {
      if (!settled) {
        settled = true;
        clearTimeout(timer);
        reject(new Error(`overlay exited early (${code}/${signal})\nstdout: ${stdout}\nstderr: ${stderr}`));
      }
    });
  });
}

test("two overlay smoke-test instances run concurrently without port collision or leaked children", async () => {
  const smokeScript = path.join(OVERLAY_DIR, "smoke-test.mjs");
  const [first, second] = await Promise.all([
    runNodeScript(smokeScript, ROOT),
    runNodeScript(smokeScript, ROOT),
  ]);
  assert.equal(first.code, 0, first.stderr + first.stdout);
  assert.equal(second.code, 0, second.stderr + second.stdout);
  assert.match(first.stdout, /\[smoke\] 全部通过/);
  assert.match(second.stdout, /\[smoke\] 全部通过/);
});

test("two ephemeral overlay servers bind distinct OS ports, isolate PID files, and clean up on exit", async () => {
  const tmpA = fs.mkdtempSync(path.join(os.tmpdir(), "overlay-ephemeral-a-"));
  const tmpB = fs.mkdtempSync(path.join(os.tmpdir(), "overlay-ephemeral-b-"));
  const dbA = path.join(tmpA, "usage.sqlite");
  const dbB = path.join(tmpB, "usage.sqlite");
  const pidA = path.join(tmpA, "a.pid");
  const pidB = path.join(tmpB, "b.pid");
  for (const [dbPath, dir] of [[dbA, tmpA], [dbB, tmpB]]) {
    const db = new DatabaseSync(dbPath);
    db.exec("CREATE TABLE session (id TEXT PRIMARY KEY, directory TEXT, time_created INTEGER, time_updated INTEGER, time_deleted INTEGER);" +
            "CREATE TABLE model_usage (id TEXT PRIMARY KEY, session_id TEXT, turn_id TEXT, query_source TEXT, provider_id TEXT, model_id TEXT, status TEXT, started_at INTEGER, first_token_at INTEGER, completed_at INTEGER, time_to_first_token_ms INTEGER, input_tokens INTEGER, output_tokens INTEGER, reasoning_tokens INTEGER, cache_read_input_tokens INTEGER);" +
            "CREATE TABLE part (id TEXT PRIMARY KEY, message_id TEXT, session_id TEXT, time_created INTEGER, time_updated INTEGER, data TEXT);");
    db.prepare("INSERT INTO session VALUES ('s1', ?, 1, 1, NULL)").run(dir);
    db.close();
  }

  let srvA;
  let srvB;
  try {
    [srvA, srvB] = await Promise.all([
      spawnOverlayEphemeral(tmpA, dbA, pidA),
      spawnOverlayEphemeral(tmpB, dbB, pidB),
    ]);
    assert.ok(Number.isInteger(srvA.port) && srvA.port > 0);
    assert.ok(Number.isInteger(srvB.port) && srvB.port > 0);
    assert.notEqual(srvA.port, srvB.port);
    assert.equal(fs.readFileSync(pidA, "utf8").trim(), String(srvA.child.pid));
    assert.equal(fs.readFileSync(pidB, "utf8").trim(), String(srvB.child.pid));

    const [resA, resB] = await Promise.all([
      fetch(srvA.url + "/api/live"),
      fetch(srvB.url + "/api/live"),
    ]);
    assert.equal(resA.status, 200);
    assert.equal(resB.status, 200);

    const waitExit = (child) => new Promise((resolve) => child.once("exit", (code, sig) => resolve({ code, sig })));
    const exA = waitExit(srvA.child);
    const exB = waitExit(srvB.child);
    srvA.child.kill("SIGTERM");
    srvB.child.kill("SIGTERM");
    await Promise.all([exA, exB]);

    assert.equal(fs.existsSync(pidA), false);
    assert.equal(fs.existsSync(pidB), false);
  } finally {
    for (const srv of [srvA, srvB]) {
      if (srv && srv.child.exitCode === null && srv.child.signalCode === null) {
        try { srv.child.kill("SIGKILL"); } catch {}
      }
    }
    fs.rmSync(tmpA, { recursive: true, force: true });
    fs.rmSync(tmpB, { recursive: true, force: true });
  }
});
