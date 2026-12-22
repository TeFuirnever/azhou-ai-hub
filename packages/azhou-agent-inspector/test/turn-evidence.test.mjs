import assert from "node:assert/strict";
import test from "node:test";
import { startTurn, finishTurn } from "../plugins/pi/turn-evidence.mjs";

test("turn evidence survives serialization, ignores stale ends and reveals only measurements", () => {
  const start = JSON.parse(JSON.stringify(startTurn("s", 1, 1800000000000)));
  assert.equal(finishTurn(start, "other", 1, 1800000000100, 6), undefined);
  assert.equal(finishTurn(start, "s", 0, 1800000000100, 6), undefined);
  assert.deepEqual(finishTurn(start, "s", 1, 1800000000100, 6), { turn_ms: 100, output: 6 });
});

test("invalid identities and malformed timings cannot produce turn evidence", () => {
  for (const [sessionId, index] of [["", 1], ["  ", 0], [null, 1], [1, 1], ["s", -1], ["s", 0.5], ["s", "0"], ["s", 2 ** 53]]) {
    assert.equal(startTurn(sessionId, index, 1), undefined);
    assert.equal(finishTurn({ sessionId, index, started: 1 }, sessionId, index, 2, 0), undefined);
  }
  const turn = startTurn("s", 0, 1.25);
  for (const bad of [-1, Infinity, NaN, "2", null, 2 ** 53]) {
    assert.equal(startTurn("s", 0, bad), undefined);
    assert.equal(finishTurn(turn, "s", 0, bad, 0), undefined);
  }
  assert.equal(finishTurn(undefined, "s", 0, 2, 0), undefined);
  assert.equal(finishTurn(turn, "s", 0, 1, 0), undefined);
  assert.equal(finishTurn({ ...turn, started: null }, "s", 0, 2, 0), undefined);
});

test("unknown counts stay absent; explicit zero and sub-millisecond timing survive", () => {
  const turn = startTurn("s", 0, 1.25);
  for (const bad of [undefined, null, -1, Infinity, NaN, "0", 0.5, false, 2 ** 53]) {
    assert.deepEqual(finishTurn(turn, "s", 0, 1.5, bad), { turn_ms: 0.25 });
  }
  assert.deepEqual(finishTurn(turn, "s", 0, 1.25, 0), { turn_ms: 0, output: 0 });
});
