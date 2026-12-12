"""Render a numerical observation without generating prose or inferring a ratio."""

import argparse
from decimal import Decimal
import json
import re
import sys


def reference(value):
    if not isinstance(value, str) or not value.isprintable():
        raise ValueError("expected file:line")
    path, _, line = value.rpartition(":")
    if not path.strip() or not re.fullmatch(r"[1-9][0-9]*", line):
        raise ValueError("expected file:line")
    longest = max(map(len, re.findall(r"`+", path)), default=0)
    fence = "`" * (longest + 1)
    padding = " " if longest else ""
    return f"{fence}{padding}{value}{padding}{fence}"


def render(data):
    if not isinstance(data, dict) or set(data) != {"location", "source", "cases"}:
        raise ValueError("expected location, source and cases")
    location = reference(data["location"])
    source = reference(data["source"])
    cases = data["cases"]
    if not isinstance(cases, list) or not cases:
        raise ValueError("missing cases")
    lines = [f"**Numerical change** {location} · {source}", "",
             "| Input | Baseline | Changed |", "| --- | --- | --- |"]
    for row in cases:
        if not isinstance(row, list) or len(row) != 3 or not isinstance(row[0], list):
            raise ValueError("expected [inputs, baseline, changed]")
        args, baseline, changed = row
        if not all(isinstance(n, Decimal) and n.is_finite() for n in [*args, baseline, changed]):
            raise ValueError("only finite numbers are accepted")
        lines.append(f"| `({', '.join(map(str, args))})` | `{baseline}` | `{changed}` |")
    return "\n".join(lines)


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare a table-only response with independent evidence")
    args = parser.parse_args()
    try:
        data = json.load(sys.stdin, parse_float=Decimal, parse_int=Decimal)
        if args.check:
            if not isinstance(data, dict) or set(data) != {"report", "evidence"} or not isinstance(data["report"], str):
                raise ValueError("expected report text and independent evidence")
            if data["report"].strip() != render(data["evidence"]):
                raise ValueError("unverified report: expected only the independently reproduced table")
        else:
            print(render(data))
    except ValueError as error:
        sys.exit(str(error))
