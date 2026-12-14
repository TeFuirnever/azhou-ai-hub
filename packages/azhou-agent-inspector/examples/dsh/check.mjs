import assert from 'node:assert/strict'
import test from 'node:test'
import { apply } from './index.mjs'

let projection
await apply({ sessionProjections: { register: async value => { projection = value } } })

function fold(start, type, data = {}, time = 1200) {
  return projection.apply(start, { type, time, data: { turn: 1, step: 1, ...data } })
}

function begin(id) {
  const state = projection.init({ id }, 0)
  return fold(fold(state, 'turn/start', {}, 1000), 'step/start')
}

function finish(state, outputTokens, kind = 'completed') {
  const usage = outputTokens === undefined ? undefined :
    { inputTokens: 20, outputTokens, totalTokens: 20 + outputTokens }
  state = fold(state, 'assistant/message', {
    message: { source: { provider: 'local', model: 'fixture' }, text: 'PRIVATE MESSAGE' },
    stream: [], usage,
  })
  assert.ok(!JSON.stringify(state).includes('PRIVATE MESSAGE'))
  const saved = projection.stateSchema.parse(JSON.parse(JSON.stringify(state)))
  const end = fold(fold(saved, 'step/end'), 'turn/end', { reason: { kind } }, 1600)
  return projection.wire.viewSchema.parse(projection.wire.view(end))
}

test('DSH: isolated turns, positive output only, no failed turn, no transcript in state', () => {
  const a = begin('A'), b = begin('B')
  assert.deepEqual(finish(a, 7), { turn_ms: 600, output: 7 })
  assert.deepEqual(finish(b, 0), { turn_ms: 600 })
  assert.deepEqual(finish(a, undefined), { turn_ms: 600 })
  assert.equal(finish(b, 10, 'aborted'), null)
  assert.equal(finish(b, 10, 'error'), null)
})

test('DSH: the native meter aggregates billed attempts, never a partial retry', () => {
  for (const outputTokens of [0, 2]) {
    const usage = { inputTokens: 1, outputTokens, totalTokens: 1 + outputTokens }
    let state = fold(begin('A'), 'assistant/attempt', { stream: [{ type: 'chunk', chunk: { type: 'usage', usage } }] })
    state = fold(fold(state, 'llm/retry'), 'llm/retry-started')
    assert.deepEqual(finish(state, 6), outputTokens === 2 ? { turn_ms: 600, output: 8 } : { turn_ms: 600 })
  }
})

test('foreign ends are ignored; invalid matching ends consume the turn', () => {
  const active = begin('A')
  const reason = { kind: 'completed' }
  assert.equal(fold(active, 'turn/end', { turn: 2, reason }), active)
  const closed = fold(active, 'turn/end', { reason }, 999)
  assert.equal(projection.wire.view(closed), null)
  assert.equal(fold(closed, 'turn/end', { reason }), closed)
  assert.equal(fold(closed, 'turn/start'), closed)
})

test('inherited history is skipped and a new turn clears the previous reading', () => {
  let state = projection.init({ id: 'B' }, 2)
  state = fold(fold(state, 'turn/start'), 'turn/end', { reason: { kind: 'completed' } })
  assert.equal(projection.wire.view(state), null)
  state = fold(state, 'turn/start', {}, 1000)
  state = fold(state, 'turn/end', { reason: { kind: 'completed' } }, 1500)
  assert.deepEqual(projection.wire.view(state), { turn_ms: 500 })
  assert.equal(projection.wire.view(fold(state, 'turn/start', { turn: 2 }, 1600)), null)
})

test('long turns discard attempt rows instead of reporting a partial count', () => {
  let state = begin('A')
  const usage = { inputTokens: 1, outputTokens: 1, totalTokens: 2 }
  for (let step = 1; step <= 171; step++) {
    state = fold(state, 'assistant/message', { step, stream: [], usage })
    state = fold(state, 'step/end', { step })
    if (step < 171) state = fold(state, 'step/start', { step: step + 1 })
  }
  assert.equal(state.rows, null)
  const ended = fold(state, 'turn/end', { reason: { kind: 'completed' } })
  assert.deepEqual(projection.wire.view(ended), { turn_ms: 200 })
})
