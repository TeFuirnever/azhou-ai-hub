import json
from pathlib import Path
import sys


sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))
from workbench_performance import performance


MAX_BYTES = 64 * 1024


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return result


def reject_constant(value):
    raise ValueError(value)


def main():
    data = sys.stdin.buffer.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        return
    try:
        payload = json.loads(data.decode("utf-8"), object_pairs_hook=unique_object,
                             parse_constant=reject_constant)
        usage = payload["context_window"]["current_usage"]
        uncached = usage["input_tokens"]
        created = usage["cache_creation_input_tokens"]
        cached = usage["cache_read_input_tokens"]
    except (ValueError, RecursionError, KeyError, TypeError):
        return
    counts = (uncached, created, cached)
    if any(type(count) is not int or count < 0 for count in counts):
        return
    rate = performance(input=sum(counts), cached=cached)["cacheHitPercent"]
    if rate is not None:
        display = "<0.1%" if 0 < rate < 0.1 else f"{rate:.1f}".rstrip("0").rstrip(".") + "%"
        print(f"Cache hit rate (latest request): {display}")


if __name__ == "__main__":
    main()
