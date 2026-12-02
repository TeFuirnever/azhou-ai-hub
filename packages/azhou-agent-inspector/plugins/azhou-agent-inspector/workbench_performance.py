from pathlib import Path
import sqlite3

QUERY = Path(__file__).with_name("performance.sql").read_text(encoding="utf-8")
FIELDS = (
    "output", "turn_ms", "model_ns", "generated", "generation_ms", "input", "cached",
    "context_used", "context_window",
)
MAX_SAFE_NUMBER = 2**53 - 1


def normalized(value):
    if type(value) in (int, float) and -MAX_SAFE_NUMBER <= value <= MAX_SAFE_NUMBER:
        return value
    return None


def performance(**facts):
    params = {name: normalized(facts.get(name)) for name in FIELDS}
    connection = sqlite3.connect(":memory:")
    try:
        connection.row_factory = sqlite3.Row
        return dict(connection.execute(QUERY, params).fetchone())
    finally:
        connection.close()
