"""Observe host timing and usage without saving conversation content."""
import json
import sys

import metrics

raw = sys.stdin.buffer.read(65537)
output = {}
try:
    if len(raw) <= 65536:
        payload = json.loads(raw)
        observe_usage = sys.argv[1:] == ["--observe-usage"]
        if not observe_usage and isinstance(payload, dict) and payload.get("hookEventName") == "Stop":
            output = {"decision": "allow"}
        metrics.record(payload, observe_usage=observe_usage)
except (ValueError, TypeError, OSError, RecursionError):
    pass
print(json.dumps(output))
