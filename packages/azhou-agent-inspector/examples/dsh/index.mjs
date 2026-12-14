import { z } from 'zod'
import { lastAssistantStreamChunk } from '@deepseek-ai/dsh-llm/assistant-stream'
import { deriveTurnTokenUsage } from '@deepseek-ai/dsh-token-meter/client'
import { finishTurn, matchesTurn, startTurn } from '../turn-evidence.mjs'

export const name = 'azhou-workbench-preview'
export const inject = ['sessionProjections']

const count = z.int().nonnegative()
const usage = z.object({
  inputTokens: count, outputTokens: count.positive(), totalTokens: count.optional(),
  cacheReadTokens: count.optional(), cacheWriteTokens: count.optional(), reasoningTokens: count.optional(),
})
const types = ['step/start', 'step/end', 'assistant/message', 'assistant/attempt', 'llm/retry', 'llm/retry-started']
const row = z.object({ type: z.enum(types), step: count, usage: usage.optional() })
const viewSchema = z.object({ turn_ms: z.number().nonnegative(), output: count.positive().optional() }).nullable()
const stateSchema = z.object({
  sessionId: z.string(), skip: count, last: z.int(), latest: viewSchema,
  open: z.object({ sessionId: z.string(), index: count, started: z.number() }).nullable(),
  rows: z.array(row).nullable(),
})

function sample({ type, data }) {
  if (type !== 'assistant/attempt' && type !== 'assistant/message') return { type, step: data.step }
  const reported = (type === 'assistant/message' ? data.usage : undefined)
    ?? lastAssistantStreamChunk(data.stream, 'usage')?.usage
  const parsed = usage.safeParse(reported)
  return parsed.success ? { type, step: data.step, usage: parsed.data } : null
}

function measuredOutput(turn, rows) {
  if (!rows) return
  const events = rows.map(({ type, step, usage }) => {
    const data = { turn, step }
    if (type === 'assistant/attempt') data.stream = [{ type: 'chunk', chunk: { type: 'usage', usage } }]
    if (type === 'assistant/message') {
      data.message = { source: { provider: '', model: '' } }
      data.stream = []
      data.usage = usage
    }
    return { type, data }
  })
  return deriveTurnTokenUsage([
    { type: 'turn/start', data: { turn } }, ...events, { type: 'turn/end', data: { turn } },
  ])?.outputTokens
}

function reduce(state, event) {
  if (state.skip) return { ...state, skip: state.skip - 1 }
  const { type, data, time } = event
  if (type === 'turn/start') {
    const open = startTurn(state.sessionId, data.turn, time)
    if (!open || open.index <= state.last) return state
    return { ...state, last: open.index, open, rows: [], latest: null }
  }
  if (!matchesTurn(state.open, state.sessionId, data?.turn)) return state
  if (type === 'turn/end') {
    const latest = data.reason.kind === 'completed'
      ? finishTurn(state.open, state.sessionId, data.turn, time, measuredOutput(data.turn, state.rows))
      : null
    return { ...state, open: null, rows: null, latest: latest ?? null }
  }
  if (!state.rows || !types.includes(type)) return state
  const fact = sample(event)
  return { ...state, rows: fact && state.rows.length < 512 ? [...state.rows, fact] : null }
}

export async function apply(ctx) {
  await ctx.sessionProjections.register({
    key: 'azhouWorkbenchPreview', stateVersion: 1, stateSchema,
    init: ({ id }, skip) => ({ sessionId: id, skip, last: -1, open: null, rows: null, latest: null }),
    apply: reduce,
    wire: { viewSchema, view: state => state.latest, summary: false },
  })
}
