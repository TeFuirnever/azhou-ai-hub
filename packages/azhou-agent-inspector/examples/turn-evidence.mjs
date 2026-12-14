function validTime(value) {
  return Number.isFinite(value) && value >= 0 && value <= Number.MAX_SAFE_INTEGER;
}

function validIdentity(sessionId, index) {
  return typeof sessionId === "string" && sessionId.trim() !== "" && Number.isSafeInteger(index) && index >= 0;
}

export function startTurn(sessionId, index, started) {
  if (!validIdentity(sessionId, index) || !validTime(started)) return;
  return { sessionId, index, started };
}

export function matchesTurn(turn, sessionId, index) {
  return validIdentity(sessionId, index) && sessionId === turn?.sessionId && index === turn.index;
}

export function finishTurn(turn, sessionId, index, ended, output) {
  if (!matchesTurn(turn, sessionId, index)) return;
  if (!validTime(turn.started) || !validTime(ended) || ended < turn.started) return;
  const turn_ms = ended - turn.started;
  return Number.isSafeInteger(output) && output >= 0 ? { turn_ms, output } : { turn_ms };
}
