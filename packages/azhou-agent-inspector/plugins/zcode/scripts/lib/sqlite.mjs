export function isSqliteExperimentalWarning(warning) {
  return Boolean(
    warning &&
      typeof warning === "object" &&
      warning.name === "ExperimentalWarning" &&
      typeof warning.message === "string" &&
      /\bSQLite\b/i.test(warning.message)
  );
}

export async function loadSqlite() {
  const prevEmit = process.emit;
  let active = true;
  function filteredEmit(event, arg, ...rest) {
    if (active && event === "warning" && isSqliteExperimentalWarning(arg)) {
      return false;
    }
    return prevEmit.call(this, event, arg, ...rest);
  }
  process.emit = filteredEmit;
  try {
    const mod = await import("node:sqlite");
    await new Promise((resolve) => process.nextTick(resolve));
    return mod;
  } finally {
    active = false;
    if (process.emit === filteredEmit) {
      process.emit = prevEmit;
    }
  }
}
