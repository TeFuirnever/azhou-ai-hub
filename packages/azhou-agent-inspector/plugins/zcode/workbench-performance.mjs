import { readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";

const query = readFileSync(new URL("./performance.sql", import.meta.url), "utf8");
const database = new DatabaseSync(":memory:");
const statement = database.prepare(query);
const fields = [
  "output", "turn_ms", "model_ns", "generated", "generation_ms", "input", "cached",
  "context_used", "context_window",
];

export function performance(facts) {
  const params = Object.fromEntries(fields.map(name => {
    const value = facts[name];
    return [name, Number.isFinite(value) && Math.abs(value) <= Number.MAX_SAFE_INTEGER ? value : null];
  }));
  return { ...statement.get(params) };
}
