"""Observe explicit host timing events without reading conversation content."""
import json
import sys

import metrics

raw = sys.stdin.buffer.read(65537)
output = {}
try:
    if len(raw) <= 65536:
        payload = json.loads(raw)
        if isinstance(payload, dict) and payload.get("hookEventName") == "Stop":
            output = {"decision": "allow"}
        metrics.record(payload)
except (ValueError, TypeError, OSError, RecursionError):
    pass
print(json.dumps(output))
